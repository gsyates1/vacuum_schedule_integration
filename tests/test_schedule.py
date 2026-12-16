"""Unit tests for the pure schedule calculations (no Home Assistant needed).

Run with:  python -m unittest discover -s tests
"""

from __future__ import annotations

from datetime import datetime, timedelta
import importlib.util
from pathlib import Path
import sys
import unittest
from zoneinfo import ZoneInfo

_PATH = Path(__file__).parents[1] / "custom_components" / "vacuum_schedule" / "schedule.py"
_spec = importlib.util.spec_from_file_location("vs_schedule", _PATH)
schedule = importlib.util.module_from_spec(_spec)
sys.modules["vs_schedule"] = schedule
_spec.loader.exec_module(schedule)

TZ = ZoneInfo("America/New_York")


def at(y, mo, d, h=0, mi=0) -> datetime:
    return datetime(y, mo, d, h, mi, tzinfo=TZ)


def iso(dt: datetime) -> str:
    return dt.isoformat()


def entry(**overrides) -> dict:
    base = {
        "id": "a",
        "enabled": True,
        "day_of_week": "sun",
        "run_time": "20:30",
        "run_window": 60,
        "announce_offset": 15,
        "announcement": "",
        "room_number": 1,
        "clean_mode": "Vac",
        "vac_frequency": 1,
        "mop_frequency": 1,
        "last_run": None,
        "last_vacuumed": None,
        "last_mopped": None,
        "last_announced": None,
    }
    base.update(overrides)
    return base


# 2026-12-13 is a Sunday.
SUN = (2026, 12, 13)


class NextOccurrenceTests(unittest.TestCase):
    def test_upcoming_today(self):
        occ = schedule.next_occurrence(entry(), at(*SUN, 10))
        self.assertEqual(occ.run_window_start, at(*SUN, 20, 30))
        self.assertEqual(occ.run_window_end, at(*SUN, 21, 30))
        self.assertEqual(occ.announce_window_start, at(*SUN, 20, 15))
        self.assertEqual(occ.announce_window_end, at(*SUN, 20, 30))
        self.assertFalse(occ.active)
        self.assertFalse(occ.announce)

    def test_later_in_week(self):
        occ = schedule.next_occurrence(entry(day_of_week="wed"), at(*SUN, 10))
        self.assertEqual(occ.run_window_start, at(2026, 12, 16, 20, 30))

    def test_announce_window(self):
        occ = schedule.next_occurrence(entry(), at(*SUN, 20, 20))
        self.assertTrue(occ.announce)
        self.assertFalse(occ.active)

    def test_announce_stops_once_announced(self):
        e = entry(last_announced=iso(at(*SUN, 20, 16)))
        self.assertFalse(schedule.next_occurrence(e, at(*SUN, 20, 20)).announce)

    def test_old_announcement_does_not_count(self):
        e = entry(last_announced=iso(at(2026, 12, 6, 20, 16)))
        self.assertTrue(schedule.next_occurrence(e, at(*SUN, 20, 20)).announce)

    def test_no_announcement_when_offset_zero(self):
        occ = schedule.next_occurrence(entry(announce_offset=0), at(*SUN, 20, 20))
        self.assertIsNone(occ.announce_window_start)
        self.assertIsNone(occ.announce_window_end)
        self.assertFalse(occ.announce)

    def test_active_in_window(self):
        occ = schedule.next_occurrence(entry(), at(*SUN, 20, 45))
        self.assertTrue(occ.active)
        self.assertEqual(occ.effective_clean_mode, "Vac")

    def test_after_run_moves_to_next_week(self):
        e = entry(last_run=iso(at(*SUN, 20, 31)), last_vacuumed=iso(at(*SUN, 20, 31)))
        occ = schedule.next_occurrence(e, at(*SUN, 20, 45))
        self.assertFalse(occ.active)
        self.assertEqual(occ.run_window_start, at(2026, 12, 20, 20, 30))

    def test_window_end_moves_to_next_week(self):
        occ = schedule.next_occurrence(entry(), at(*SUN, 21, 30))
        self.assertEqual(occ.run_window_start, at(2026, 12, 20, 20, 30))

    def test_disabled_computed_but_never_active(self):
        e = entry(enabled=False)
        occ = schedule.next_occurrence(e, at(*SUN, 20, 45))
        self.assertEqual(occ.run_window_start, at(*SUN, 20, 30))
        self.assertFalse(occ.active)
        self.assertFalse(schedule.next_occurrence(e, at(*SUN, 20, 20)).announce)

    def test_edit_to_later_time_runs_again(self):
        e = entry(run_time="22:00", last_run=iso(at(*SUN, 20, 31)), last_vacuumed=iso(at(*SUN, 20, 31)))
        occ = schedule.next_occurrence(e, at(*SUN, 21, 0))
        self.assertEqual(occ.run_window_start, at(*SUN, 22, 0))

    def test_dst_local_time_kept(self):
        # DST ends 2026-11-01 in New York; the run stays at 20:30 local.
        occ = schedule.next_occurrence(entry(), at(2026, 10, 30, 12))
        self.assertEqual(occ.run_window_start, at(2026, 11, 1, 20, 30))
        self.assertEqual(occ.run_window_start.utcoffset(), timedelta(hours=-5))


class FrequencyTests(unittest.TestCase):
    def test_vac_every_two_weeks_skips_off_week(self):
        e = entry(vac_frequency=2, last_vacuumed=iso(at(2026, 12, 6, 20, 31)))
        occ = schedule.next_occurrence(e, at(*SUN, 10))
        self.assertEqual(occ.run_window_start, at(2026, 12, 20, 20, 30))
        self.assertEqual(occ.effective_clean_mode, "Vac")

    def test_mop_only_off_week_skips(self):
        e = entry(clean_mode="Mop", mop_frequency=3, last_mopped=iso(at(2026, 12, 6, 20, 31)))
        occ = schedule.next_occurrence(e, at(*SUN, 10))
        self.assertEqual(occ.run_window_start, at(2026, 12, 27, 20, 30))
        self.assertEqual(occ.effective_clean_mode, "Mop")

    def test_vac_mop_all_combinations(self):
        last_week = iso(at(2026, 12, 6, 20, 31))
        cases = [
            ({}, "Vac+Mop"),
            ({"mop_frequency": 2, "last_mopped": last_week}, "Vac"),
            ({"vac_frequency": 2, "last_vacuumed": last_week}, "Mop"),
        ]
        for overrides, expected in cases:
            with self.subTest(overrides=overrides):
                e = entry(clean_mode="Vac+Mop", **overrides)
                occ = schedule.next_occurrence(e, at(*SUN, 10))
                self.assertEqual(occ.run_window_start, at(*SUN, 20, 30))
                self.assertEqual(occ.effective_clean_mode, expected)

    def test_vac_mop_nothing_due_skips(self):
        last_week = iso(at(2026, 12, 6, 20, 31))
        e = entry(
            clean_mode="Vac+Mop",
            vac_frequency=2,
            mop_frequency=2,
            last_vacuumed=last_week,
            last_mopped=last_week,
        )
        occ = schedule.next_occurrence(e, at(*SUN, 10))
        self.assertEqual(occ.run_window_start, at(2026, 12, 20, 20, 30))
        self.assertEqual(occ.effective_clean_mode, "Vac+Mop")

    def test_frequency_is_calendar_days(self):
        # Ran late last week (23:00); this week's 20:30 run is still due.
        e = entry(run_window=180, run_time="20:30", last_vacuumed=iso(at(2026, 12, 6, 23, 0)))
        occ = schedule.next_occurrence(e, at(*SUN, 10))
        self.assertEqual(occ.run_window_start, at(*SUN, 20, 30))


class ValidationTests(unittest.TestCase):
    def test_overlap_with_buffer_rejected(self):
        other = entry(id="b", run_time="20:30", run_window=60)
        new = entry(id="c", run_time="21:40", run_window=30)
        with self.assertRaises(schedule.ScheduleError):
            schedule.validate_schedule(new, [other], run_buffer=15)

    def test_after_buffer_allowed(self):
        other = entry(id="b", run_time="20:30", run_window=60)
        new = entry(id="c", run_time="21:45", run_window=30)
        schedule.validate_schedule(new, [other], run_buffer=15)

    def test_before_other_needs_buffer(self):
        other = entry(id="b", run_time="20:30", run_window=60)
        new = entry(id="c", run_time="19:30", run_window=50)
        with self.assertRaises(schedule.ScheduleError):
            schedule.validate_schedule(new, [other], run_buffer=15)

    def test_other_day_ignored(self):
        other = entry(id="b", day_of_week="mon")
        schedule.validate_schedule(entry(id="c"), [other], run_buffer=15)

    def test_update_ignores_itself(self):
        e = entry(id="b")
        schedule.validate_schedule(dict(e, run_time="20:40"), [e], run_buffer=15)

    def test_window_past_midnight_rejected(self):
        with self.assertRaises(schedule.ScheduleError):
            schedule.validate_schedule(entry(run_time="23:30", run_window=60), [], run_buffer=5)

    def test_bad_values_rejected(self):
        for overrides in (
            {"day_of_week": "sunday"},
            {"clean_mode": "Vacuum"},
            {"vac_frequency": 0},
            {"mop_frequency": 53},
            {"announce_offset": -1},
            {"run_window": 0},
        ):
            with self.subTest(overrides=overrides), self.assertRaises(schedule.ScheduleError):
                schedule.validate_schedule(entry(**overrides), [], run_buffer=5)

    def test_sort_sunday_first(self):
        entries = [
            entry(id="1", day_of_week="sat", run_time="08:00"),
            entry(id="2", day_of_week="sun", run_time="20:00"),
            entry(id="3", day_of_week="sun", run_time="08:00"),
        ]
        self.assertEqual([e["id"] for e in sorted(entries, key=schedule.sort_key)], ["3", "2", "1"])


if __name__ == "__main__":
    unittest.main()
