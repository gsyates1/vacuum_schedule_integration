"""Per-vacuum schedule and room storage, the minute tick, and events."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
import uuid

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_RUN_BUFFER,
    CONF_VACUUM,
    DEFAULT_RUN_BUFFER,
    DEFAULT_RUN_WINDOW,
    EVENT_ANNOUNCE,
    EVENT_RUN,
    STORAGE_VERSION,
    storage_key,
)
from .schedule import (
    Occurrence,
    ScheduleError,
    includes_mop,
    includes_vac,
    next_occurrence,
    sort_key,
    validate_schedule,
)

# Settable fields of a schedule entry and their defaults on add.
SCHEDULE_DEFAULTS = {
    "enabled": True,
    "run_window": DEFAULT_RUN_WINDOW,
    "announce_offset": 0,
    "announcement": "",
    "vac_frequency": 1,
    "mop_frequency": 1,
}
SCHEDULE_FIELDS = (
    "enabled",
    "day_of_week",
    "run_time",
    "run_window",
    "announce_offset",
    "announcement",
    "clean_mode",
    "vac_frequency",
    "mop_frequency",
)


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()


class ScheduleManager:
    """Holds one vacuum's rooms and schedule entries."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the manager."""
        self.hass = hass
        self.entry = entry
        self.vacuum_entity: str = entry.data[CONF_VACUUM]
        self._store: Store[dict] = Store(hass, STORAGE_VERSION, storage_key(entry.entry_id))
        self._rooms: list[dict] = []
        self._next_room_number = 1
        self._schedules: list[dict] = []
        self._occurrences: dict[str, Occurrence | None] = {}
        self._listeners: list[CALLBACK_TYPE] = []
        self.schedule_entity: str | None = None

    @property
    def run_buffer(self) -> int:
        """Return the minimum gap between runs on the same day, in minutes."""
        return int(
            self.entry.options.get(
                CONF_RUN_BUFFER, self.entry.data.get(CONF_RUN_BUFFER, DEFAULT_RUN_BUFFER)
            )
        )

    # Storage -----------------------------------------------------------------

    async def async_load(self) -> None:
        """Load stored rooms and schedules."""
        data = await self._store.async_load() or {}
        self._rooms = data.get("rooms", [])
        self._next_room_number = data.get("next_room_number", 1)
        self._schedules = data.get("schedules", [])
        self._recompute(dt_util.now())

    async def _async_commit(self) -> None:
        """Save, recompute and tell listeners."""
        await self._store.async_save(
            {
                "rooms": self._rooms,
                "next_room_number": self._next_room_number,
                "schedules": self._schedules,
            }
        )
        self._recompute(dt_util.now())

    # Listeners and tick ------------------------------------------------------

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> Callable[[], None]:
        """Call `listener` whenever the computed state changes."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def _recompute(self, now: datetime) -> None:
        now = dt_util.as_local(now)
        self._occurrences = {
            entry["id"]: next_occurrence(entry, now) for entry in self._schedules
        }
        for listener in list(self._listeners):
            listener()

    @callback
    def async_tick(self, now: datetime) -> None:
        """Recompute every entry and fire events for those that are due."""
        self._recompute(now)
        for entry in self._schedules:
            occurrence = self._occurrences.get(entry["id"])
            if occurrence is None:
                continue
            if occurrence.announce:
                self.hass.bus.async_fire(EVENT_ANNOUNCE, self._event_data(entry, occurrence))
            if occurrence.active:
                self.hass.bus.async_fire(EVENT_RUN, self._event_data(entry, occurrence))

    def _event_data(self, entry: dict, occurrence: Occurrence) -> dict:
        room = self._room_by_number(entry["room_number"])
        return {
            "vacuum_entity": self.vacuum_entity,
            "schedule_entity": self.schedule_entity,
            "schedule_id": entry["id"],
            "room_number": entry["room_number"],
            "room_name": room["room_name"],
            "segment": room["segment"],
            "effective_clean_mode": occurrence.effective_clean_mode,
            "announcement": entry["announcement"],
            "announce_offset": entry["announce_offset"],
            "run_window_start": occurrence.run_window_start.isoformat(),
            "run_window_end": occurrence.run_window_end.isoformat(),
        }

    # Views -------------------------------------------------------------------

    @property
    def next_entry(self) -> tuple[dict, Occurrence] | None:
        """Return the enabled entry that runs next, with its occurrence."""
        candidates = [
            (entry, occurrence)
            for entry in self._schedules
            if entry["enabled"]
            and (occurrence := self._occurrences.get(entry["id"])) is not None
        ]
        if not candidates:
            return None
        return min(candidates, key=lambda item: item[1].run_window_start)

    def schedule_view(self, entry: dict) -> dict:
        """Return an entry's stored and computed fields, JSON-safe."""
        occurrence = self._occurrences.get(entry["id"])
        room = self._room_by_number(entry["room_number"])
        return {
            "id": entry["id"],
            **{key: entry[key] for key in SCHEDULE_FIELDS},
            "room_number": entry["room_number"],
            "room_name": room["room_name"] if room else None,
            "last_run": entry.get("last_run"),
            "last_vacuumed": entry.get("last_vacuumed"),
            "last_mopped": entry.get("last_mopped"),
            "last_announced": entry.get("last_announced"),
            "run_window_start": _iso(occurrence and occurrence.run_window_start),
            "run_window_end": _iso(occurrence and occurrence.run_window_end),
            "announce_window_start": _iso(occurrence and occurrence.announce_window_start),
            "announce_window_end": _iso(occurrence and occurrence.announce_window_end),
            "effective_clean_mode": occurrence.effective_clean_mode if occurrence else None,
            "active": occurrence.active if occurrence else False,
            "announce": occurrence.announce if occurrence else False,
        }

    def schedule_views(self) -> list[dict]:
        """Return every entry's view, Sunday first, then by run time."""
        return [self.schedule_view(entry) for entry in sorted(self._schedules, key=sort_key)]

    # Schedule entries ----------------------------------------------------------

    def _schedule(self, schedule_id: str) -> dict:
        for entry in self._schedules:
            if entry["id"] == schedule_id:
                return entry
        raise ScheduleError(f"No schedule entry with ID {schedule_id}.")

    async def async_add_schedule(self, data: dict) -> dict:
        """Add an entry. `data` holds entry fields plus `room_name`."""
        entry = {"id": uuid.uuid4().hex, **SCHEDULE_DEFAULTS}
        entry.update({key: data[key] for key in SCHEDULE_FIELDS if key in data})
        entry["room_number"] = self._room_by_name(data["room_name"])["room_number"]
        entry.update(last_run=None, last_vacuumed=None, last_mopped=None, last_announced=None)
        validate_schedule(entry, self._schedules, self.run_buffer)
        self._schedules.append(entry)
        await self._async_commit()
        return self.schedule_view(entry)

    async def async_update_schedule(self, schedule_id: str, changes: dict) -> dict:
        """Change some of an entry's fields (`room_name` to change the room)."""
        current = self._schedule(schedule_id)
        entry = {**current, **{key: changes[key] for key in SCHEDULE_FIELDS if key in changes}}
        if "room_name" in changes:
            entry["room_number"] = self._room_by_name(changes["room_name"])["room_number"]
        validate_schedule(entry, self._schedules, self.run_buffer)
        current.update(entry)
        await self._async_commit()
        return self.schedule_view(current)

    async def async_delete_schedule(self, schedule_id: str) -> None:
        """Delete an entry."""
        self._schedules.remove(self._schedule(schedule_id))
        await self._async_commit()

    async def async_has_run(self, schedule_id: str) -> dict:
        """Record that a run happened now.

        If now is inside the entry's run window, also record whether the run
        vacuumed and/or mopped, from that run's effective clean mode.
        """
        entry = self._schedule(schedule_id)
        now = dt_util.now()
        occurrence = next_occurrence(entry, now)
        entry["last_run"] = now.isoformat()
        if occurrence is not None and occurrence.run_window_start <= now:
            if includes_vac(occurrence.effective_clean_mode):
                entry["last_vacuumed"] = now.isoformat()
            if includes_mop(occurrence.effective_clean_mode):
                entry["last_mopped"] = now.isoformat()
        await self._async_commit()
        return {
            "last_run": entry["last_run"],
            "last_vacuumed": entry["last_vacuumed"],
            "last_mopped": entry["last_mopped"],
        }

    async def async_has_announced(self, schedule_id: str) -> dict:
        """Record that an announcement was made now."""
        entry = self._schedule(schedule_id)
        entry["last_announced"] = dt_util.now().isoformat()
        await self._async_commit()
        return {"last_announced": entry["last_announced"]}

    # Rooms -------------------------------------------------------------------

    def _room_by_number(self, room_number: int) -> dict | None:
        return next((r for r in self._rooms if r["room_number"] == room_number), None)

    def _room_by_name(self, room_name: str) -> dict:
        wanted = room_name.strip().casefold()
        for room in self._rooms:
            if room["room_name"].casefold() == wanted:
                return room
        raise ScheduleError(f"No room named {room_name!r} for this vacuum.")

    def _check_room_name(self, room_name: str, room_number: int | None = None) -> str:
        name = room_name.strip()
        if not name:
            raise ScheduleError("Room name can't be empty.")
        for room in self._rooms:
            if room["room_number"] != room_number and room["room_name"].casefold() == name.casefold():
                raise ScheduleError(f"There is already a room named {room['room_name']!r}.")
        return name

    def room_names(self) -> list[str]:
        """Return room names, sorted."""
        return sorted((r["room_name"] for r in self._rooms), key=str.casefold)

    def rooms(self) -> list[dict]:
        """Return rooms sorted by room number."""
        return [dict(r) for r in sorted(self._rooms, key=lambda r: r["room_number"])]

    async def async_add_room(self, room_name: str, segment: int) -> dict:
        """Add a room with the next room number."""
        room = {
            "room_number": self._next_room_number,
            "room_name": self._check_room_name(room_name),
            "segment": segment,
        }
        self._next_room_number += 1
        self._rooms.append(room)
        await self._async_commit()
        return dict(room)

    async def async_update_room(
        self, room_number: int, room_name: str | None, segment: int | None
    ) -> dict:
        """Rename a room and/or change its segment."""
        room = self._room_by_number(room_number)
        if room is None:
            raise ScheduleError(f"No room with number {room_number}.")
        if room_name is not None:
            room["room_name"] = self._check_room_name(room_name, room_number)
        if segment is not None:
            room["segment"] = segment
        await self._async_commit()
        return dict(room)

    async def async_delete_room(self, room_number: int) -> None:
        """Delete a room that no schedule entry uses."""
        room = self._room_by_number(room_number)
        if room is None:
            raise ScheduleError(f"No room with number {room_number}.")
        if any(entry["room_number"] == room_number for entry in self._schedules):
            raise ScheduleError(
                f"{room['room_name']} is used by a schedule entry; change or delete that entry first."
            )
        self._rooms.remove(room)
        await self._async_commit()
