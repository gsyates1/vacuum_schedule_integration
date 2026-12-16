"""Schedule calculations for Vacuum Schedule.

This module has no Home Assistant imports so it can be unit-tested on its own.
Schedule entries are plain dicts (as stored); times are aware datetimes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta

DAYS = ("sun", "mon", "tue", "wed", "thu", "fri", "sat")
_PY_WEEKDAY = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}

MODE_VAC = "Vac"
MODE_MOP = "Mop"
MODE_VAC_MOP = "Vac+Mop"
CLEAN_MODES = (MODE_VAC, MODE_MOP, MODE_VAC_MOP)

MINUTES_PER_DAY = 24 * 60
MAX_FREQUENCY_WEEKS = 52


class ScheduleError(ValueError):
    """A schedule entry or room failed validation, or was not found."""


@dataclass(frozen=True, slots=True)
class Occurrence:
    """The next run of a schedule entry, as of a given moment."""

    run_window_start: datetime
    run_window_end: datetime
    announce_window_start: datetime | None
    announce_window_end: datetime | None
    effective_clean_mode: str
    active: bool
    announce: bool


def parse_time(value: str) -> time:
    """Parse a stored "HH:MM" run time."""
    return time.fromisoformat(value)


def parse_datetime(value: str | None) -> datetime | None:
    """Parse a stored ISO datetime, or None."""
    return None if value is None else datetime.fromisoformat(value)


def includes_vac(mode: str | None) -> bool:
    """Return True if the clean mode vacuums."""
    return mode in (MODE_VAC, MODE_VAC_MOP)


def includes_mop(mode: str | None) -> bool:
    """Return True if the clean mode mops."""
    return mode in (MODE_MOP, MODE_VAC_MOP)


def _is_due(last: datetime | None, start: datetime, frequency_weeks: int) -> bool:
    """Return True if enough calendar days separate the last clean and start.

    A clean earlier on the same day as `start` doesn't block it: that only
    happens when an entry that already ran is moved later the same day, and
    it should then run again.
    """
    if last is None:
        return True
    days = (start.date() - last.astimezone(start.tzinfo).date()).days
    return days == 0 or days >= 7 * frequency_weeks


def effective_clean_mode(entry: dict, start: datetime) -> str | None:
    """Return what the run starting at `start` will do, or None to skip it."""
    mode = entry["clean_mode"]
    vac = includes_vac(mode) and _is_due(
        parse_datetime(entry.get("last_vacuumed")), start, entry["vac_frequency"]
    )
    mop = includes_mop(mode) and _is_due(
        parse_datetime(entry.get("last_mopped")), start, entry["mop_frequency"]
    )
    if vac and mop:
        return MODE_VAC_MOP
    if vac:
        return MODE_VAC
    if mop:
        return MODE_MOP
    return None


def next_occurrence(entry: dict, now: datetime) -> Occurrence | None:
    """Return the entry's next run as of `now` (a local, aware datetime).

    The next run is the earliest weekly occurrence whose window has not ended,
    which has not already run, and which has something due (not a skip).
    It is computed even for disabled entries, but they are never active.
    """
    tz = now.tzinfo
    run_time = parse_time(entry["run_time"])
    window = timedelta(minutes=entry["run_window"])
    offset = entry["announce_offset"]
    last_run = parse_datetime(entry.get("last_run"))
    last_announced = parse_datetime(entry.get("last_announced"))
    enabled = entry["enabled"]

    days_ahead = (_PY_WEEKDAY[entry["day_of_week"]] - now.weekday()) % 7
    first_day = now.date() + timedelta(days=days_ahead)

    # Every frequency is due within MAX_FREQUENCY_WEEKS weeks, so this ends.
    for week in range(MAX_FREQUENCY_WEEKS + 2):
        start = datetime.combine(first_day + timedelta(weeks=week), run_time, tz)
        end = start + window
        if end <= now:
            continue
        if last_run is not None and last_run >= start:
            continue
        mode = effective_clean_mode(entry, start)
        if mode is None:
            continue

        announce_start = start - timedelta(minutes=offset) if offset > 0 else None
        active = enabled and start <= now < end
        announce = (
            enabled
            and announce_start is not None
            and announce_start <= now < start
            and (last_announced is None or last_announced < announce_start)
        )
        return Occurrence(
            run_window_start=start,
            run_window_end=end,
            announce_window_start=announce_start,
            announce_window_end=start if announce_start is not None else None,
            effective_clean_mode=mode,
            active=active,
            announce=announce,
        )
    return None


def sort_key(entry: dict) -> tuple[int, str]:
    """Sort entries Sunday first, then by run time."""
    return (DAYS.index(entry["day_of_week"]), entry["run_time"])


def validate_schedule(entry: dict, others: list[dict], run_buffer: int) -> None:
    """Validate one entry against the field rules and the vacuum's other entries.

    Raise ScheduleError with a readable message if it is invalid.
    """
    if entry["day_of_week"] not in DAYS:
        raise ScheduleError(f"Day of week must be one of {', '.join(DAYS)}.")
    if entry["clean_mode"] not in CLEAN_MODES:
        raise ScheduleError(f"Clean mode must be one of {', '.join(CLEAN_MODES)}.")
    for key, label in (("vac_frequency", "Vac"), ("mop_frequency", "Mop")):
        if not 1 <= entry[key] <= MAX_FREQUENCY_WEEKS:
            raise ScheduleError(
                f"{label} frequency must be between 1 and {MAX_FREQUENCY_WEEKS} weeks."
            )
    if not 0 <= entry["announce_offset"] <= MINUTES_PER_DAY:
        raise ScheduleError("Announce offset must be between 0 and 1440 minutes.")
    if entry["run_window"] < 1:
        raise ScheduleError("Run window must be at least 1 minute.")

    start = _minutes(entry["run_time"])
    end = start + entry["run_window"]
    if end > MINUTES_PER_DAY:
        raise ScheduleError("The run window must end by midnight.")

    for other in others:
        if other["id"] == entry.get("id") or other["day_of_week"] != entry["day_of_week"]:
            continue
        other_start = _minutes(other["run_time"])
        other_end = other_start + other["run_window"]
        if start < other_end + run_buffer and other_start < end + run_buffer:
            raise ScheduleError(
                f"This run overlaps the {entry['day_of_week'].capitalize()} "
                f"{other['run_time']} run, including the {run_buffer}-minute run buffer."
            )


def _minutes(run_time: str) -> int:
    value = parse_time(run_time)
    return value.hour * 60 + value.minute
