"""The `<vacuum name> Schedule` sensor."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import ATTR_SCHEDULES

if TYPE_CHECKING:
    from . import VacuumScheduleConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VacuumScheduleConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the schedule sensor for one vacuum."""
    async_add_entities([VacuumScheduleSensor(entry)])


class VacuumScheduleSensor(SensorEntity):
    """State: the next run start. Attributes: every schedule entry."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_should_poll = False
    _attr_icon = "mdi:robot-vacuum"
    _unrecorded_attributes = frozenset({ATTR_SCHEDULES})

    def __init__(self, entry: VacuumScheduleConfigEntry) -> None:
        """Initialize the sensor."""
        self._manager = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_schedule"
        self._attr_name = f"{entry.title} Schedule"

    async def async_added_to_hass(self) -> None:
        """Follow the manager's updates."""
        self._manager.schedule_entity = self.entity_id
        self.async_on_remove(self._manager.async_add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> datetime | None:
        """Return the start of the next run."""
        nxt = self._manager.next_entry
        return nxt[1].run_window_start if nxt else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the schedule entries."""
        nxt = self._manager.next_entry
        views = self._manager.schedule_views()
        return {
            "vacuum_entity": self._manager.vacuum_entity,
            "count": len(views),
            "next_entry_id": nxt[0]["id"] if nxt else None,
            ATTR_SCHEDULES: views,
        }
