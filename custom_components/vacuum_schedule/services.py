"""Actions for Vacuum Schedule. Every action targets one schedule sensor."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_registry as er

from .const import (
    DOMAIN,
    SERVICE_ADD_ROOM,
    SERVICE_ADD_SCHEDULE,
    SERVICE_DELETE_ROOM,
    SERVICE_DELETE_SCHEDULE,
    SERVICE_GET_ROOM_NAMES,
    SERVICE_GET_ROOMS,
    SERVICE_HAS_ANNOUNCED,
    SERVICE_HAS_RUN,
    SERVICE_UPDATE_ROOM,
    SERVICE_UPDATE_SCHEDULE,
)
from .manager import ScheduleManager
from .schedule import CLEAN_MODES, DAYS, MAX_FREQUENCY_WEEKS, MINUTES_PER_DAY, ScheduleError

_TARGET = {vol.Required(ATTR_ENTITY_ID): cv.entity_ids}
_SCHEDULE_ID = {vol.Required("schedule_id"): cv.string}
_ROOM_NUMBER = {vol.Required("room_number"): vol.Coerce(int)}

_FREQUENCY = vol.All(vol.Coerce(int), vol.Range(min=1, max=MAX_FREQUENCY_WEEKS))
_MINUTES = vol.All(vol.Coerce(int), vol.Range(min=0, max=MINUTES_PER_DAY))
_SEGMENT = vol.All(vol.Coerce(int), vol.Range(min=0))


def _schedule_fields(required: bool) -> dict:
    """Entry fields; on add the key fields are required."""
    req = vol.Required if required else vol.Optional
    return {
        vol.Optional("enabled"): cv.boolean,
        req("day_of_week"): vol.All(cv.string, vol.Lower, vol.In(DAYS)),
        req("run_time"): cv.time,
        vol.Optional("run_window"): vol.All(vol.Coerce(int), vol.Range(min=1, max=MINUTES_PER_DAY)),
        vol.Optional("announce_offset"): _MINUTES,
        vol.Optional("announcement"): cv.string,
        req("room_name"): cv.string,
        req("clean_mode"): vol.In(CLEAN_MODES),
        vol.Optional("vac_frequency"): _FREQUENCY,
        vol.Optional("mop_frequency"): _FREQUENCY,
    }


def _entry_data(call: ServiceCall) -> dict[str, Any]:
    """Service data without the target, with run_time as "HH:MM"."""
    data = {k: v for k, v in call.data.items() if k not in (ATTR_ENTITY_ID, "schedule_id")}
    if "run_time" in data:
        data["run_time"] = data["run_time"].strftime("%H:%M")
    return data


def _manager(hass: HomeAssistant, call: ServiceCall) -> ScheduleManager:
    """Return the manager behind the one targeted schedule sensor."""
    entity_ids = call.data[ATTR_ENTITY_ID]
    if len(entity_ids) != 1:
        raise ServiceValidationError("Target exactly one Vacuum Schedule sensor.")
    reg_entry = er.async_get(hass).async_get(entity_ids[0])
    if reg_entry is None or reg_entry.platform != DOMAIN or reg_entry.config_entry_id is None:
        raise ServiceValidationError(f"{entity_ids[0]} is not a Vacuum Schedule sensor.")
    config_entry = hass.config_entries.async_get_entry(reg_entry.config_entry_id)
    if config_entry is None or config_entry.state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(f"{entity_ids[0]} is not loaded.")
    return config_entry.runtime_data


type _Handler = Callable[[ScheduleManager, ServiceCall], Awaitable[ServiceResponse]]


@callback
def async_register_services(hass: HomeAssistant) -> None:
    """Register every Vacuum Schedule action."""

    def register(
        name: str, fields: dict, handler: _Handler, response: SupportsResponse
    ) -> None:
        async def handle(call: ServiceCall) -> ServiceResponse:
            try:
                return await handler(_manager(hass, call), call)
            except ScheduleError as err:
                raise ServiceValidationError(str(err)) from err

        hass.services.async_register(
            DOMAIN, name, handle, schema=vol.Schema({**_TARGET, **fields}), supports_response=response
        )

    optional = SupportsResponse.OPTIONAL

    async def add_schedule(m: ScheduleManager, call: ServiceCall) -> ServiceResponse:
        return await m.async_add_schedule(_entry_data(call))

    async def update_schedule(m: ScheduleManager, call: ServiceCall) -> ServiceResponse:
        return await m.async_update_schedule(call.data["schedule_id"], _entry_data(call))

    async def delete_schedule(m: ScheduleManager, call: ServiceCall) -> ServiceResponse:
        await m.async_delete_schedule(call.data["schedule_id"])
        return None

    async def has_run(m: ScheduleManager, call: ServiceCall) -> ServiceResponse:
        return await m.async_has_run(call.data["schedule_id"])

    async def has_announced(m: ScheduleManager, call: ServiceCall) -> ServiceResponse:
        return await m.async_has_announced(call.data["schedule_id"])

    async def get_room_names(m: ScheduleManager, call: ServiceCall) -> ServiceResponse:
        return {"room_names": m.room_names()}

    async def get_rooms(m: ScheduleManager, call: ServiceCall) -> ServiceResponse:
        return {"rooms": m.rooms()}

    async def add_room(m: ScheduleManager, call: ServiceCall) -> ServiceResponse:
        return await m.async_add_room(call.data["room_name"], call.data["segment"])

    async def update_room(m: ScheduleManager, call: ServiceCall) -> ServiceResponse:
        return await m.async_update_room(
            call.data["room_number"], call.data.get("room_name"), call.data.get("segment")
        )

    async def delete_room(m: ScheduleManager, call: ServiceCall) -> ServiceResponse:
        await m.async_delete_room(call.data["room_number"])
        return None

    register(SERVICE_ADD_SCHEDULE, _schedule_fields(required=True), add_schedule, optional)
    register(
        SERVICE_UPDATE_SCHEDULE,
        {**_SCHEDULE_ID, **_schedule_fields(required=False)},
        update_schedule,
        optional,
    )
    register(SERVICE_DELETE_SCHEDULE, _SCHEDULE_ID, delete_schedule, SupportsResponse.NONE)
    register(SERVICE_HAS_RUN, _SCHEDULE_ID, has_run, optional)
    register(SERVICE_HAS_ANNOUNCED, _SCHEDULE_ID, has_announced, optional)
    register(SERVICE_GET_ROOM_NAMES, {}, get_room_names, SupportsResponse.ONLY)
    register(SERVICE_GET_ROOMS, {}, get_rooms, SupportsResponse.ONLY)
    register(
        SERVICE_ADD_ROOM,
        {vol.Required("room_name"): cv.string, vol.Required("segment"): _SEGMENT},
        add_room,
        optional,
    )
    register(
        SERVICE_UPDATE_ROOM,
        {
            **_ROOM_NUMBER,
            vol.Optional("room_name"): cv.string,
            vol.Optional("segment"): _SEGMENT,
        },
        update_room,
        optional,
    )
    register(SERVICE_DELETE_ROOM, _ROOM_NUMBER, delete_room, SupportsResponse.NONE)
