"""Vacuum Schedule: weekly cleaning schedules for robot vacuums."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import CARDS_FILE, CARDS_URL, DOMAIN, STORAGE_VERSION, storage_key
from .manager import ScheduleManager
from .services import async_register_services

PLATFORMS = [Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type VacuumScheduleConfigEntry = ConfigEntry[ScheduleManager]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the integration's actions and serve its cards."""
    async_register_services(hass)
    await _async_register_cards(hass)
    return True


async def _async_register_cards(hass: HomeAssistant) -> None:
    """Serve the cards' JavaScript and load it on every dashboard."""
    if hass.http is None:
        return
    path = Path(__file__).parent / "frontend" / CARDS_FILE
    await hass.http.async_register_static_paths([StaticPathConfig(CARDS_URL, str(path), False)])
    # The version in the URL makes browsers fetch the new file after an update.
    integration = await async_get_integration(hass, DOMAIN)
    add_extra_js_url(hass, f"{CARDS_URL}?v={integration.version}")


async def async_setup_entry(hass: HomeAssistant, entry: VacuumScheduleConfigEntry) -> bool:
    """Set up one vacuum's schedule."""
    manager = ScheduleManager(hass, entry)
    await manager.async_load()
    entry.runtime_data = manager

    entry.async_on_unload(async_track_time_change(hass, manager.async_tick, second=0))
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: VacuumScheduleConfigEntry) -> bool:
    """Unload one vacuum's schedule."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete a removed vacuum's stored rooms and schedules."""
    await Store(hass, STORAGE_VERSION, storage_key(entry.entry_id)).async_remove()


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
