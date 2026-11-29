"""The weekly digest: last finished week, in a few honest lines."""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from odeda.analytics import digest as D
from odeda.api.server import create_app


def _run(store, activity_id, day, km):
    store.upsert("activities", ["activity_id"], {
        "activity_id": activity_id, "day": day, "start_time_local": f"{day}T06:30:00",
        "activity_type": "running", "activity_name": "Run", "distance_m": km * 1000.0,
        "duration_s": km * 330.0, "moving_time_s": km * 330.0, "avg_hr": 150.0,
        "trimp": 60.0,
    })
    store.conn.commit()


def _weigh(store, day, kg):
    store.upsert("body_composition", ["day"], {"day": day, "weight_kg": kg})
    store.conn.commit()


class TestLastFullWeek:
    def test_midweek_gives_the_week_before(self):
        # Wed 2026-11-25 is in the week Mon 23 Nov; the last finished week is 16-22 Nov.
        assert D.last_full_week(date(2026, 11, 25)) == ("2026-11-16", "2026-11-22")

    def test_monday_gives_the_week_that_just_ended(self):
        assert D.last_full_week(date(2026, 11, 23)) == ("2026-11-16", "2026-11-22")

    def test_sunday_is_still_inside_its_own_week(self):
        assert D.last_full_week(date(2026, 11, 22)) == ("2026-11-09", "2026-11-15")

    def test_new_year_crosses_the_year(self):
        assert D.last_full_week(date(2027, 1, 2)) == ("2026-12-21", "2026-12-27")


class TestDigest:
    def test_no_data_says_so(self, store):
        d = D.compute_digest(store, date(2026, 11, 25))
        assert d["week"] == "2026-W47"
        assert d["lines"] == ["No training logged."] and d["notes"] == []

    def test_without_a_plan_it_sums_the_week(self, store):
        # 8 + 12 = 20 km in 16-22 Nov; the run on the 23rd is next week's.
        _run(store, "a", "2026-11-17", 8)
        _run(store, "b", "2026-11-21", 12)
        _run(store, "c", "2026-11-23", 5)
        d = D.compute_digest(store, date(2026, 11, 25))
        assert d["run_km"] == 20.0
        assert d["lines"][0].startswith("Ran 20 km across 2 sessions")

    def test_weight_is_week_average_against_week_before(self, store):
        # Before: 96.0, 96.4 -> 96.2. Now: 95.6, 95.8 -> 95.7. Change -0.5.
        _run(store, "a", "2026-11-17", 8)
        for day, kg in [("2026-11-10", 96.0), ("2026-11-12", 96.4),
                        ("2026-11-17", 95.6), ("2026-11-20", 95.8)]:
            _weigh(store, day, kg)
        d = D.compute_digest(store, date(2026, 11, 25))
        assert d["weight"] == {"avg_kg": 95.7, "change_kg": -0.5, "weigh_ins": 2}
        assert "Weight down 0.5 kg to 95.7 kg (weekly average)." in d["lines"]
        assert d["notes"] == ["Weight down 0.5 kg to 95.7 kg (weekly average)."]

    def test_a_small_change_is_called_steady(self, store):
        _run(store, "a", "2026-11-17", 8)
        for day, kg in [("2026-11-11", 96.0), ("2026-11-18", 96.1)]:
            _weigh(store, day, kg)
        d = D.compute_digest(store, date(2026, 11, 25))
        assert any(line.startswith("Weight steady at 96.1") for line in d["lines"])

    def test_no_weight_line_without_a_reading_the_week_before(self, store):
        _run(store, "a", "2026-11-17", 8)
        _weigh(store, "2026-11-18", 96.0)
        assert D.compute_digest(store, date(2026, 11, 25))["weight"] is None


def test_endpoint_answers(settings):
    with TestClient(create_app(settings)) as client:
        body = client.get("/api/digest").json()
    assert body["lines"]
    assert body["start"] < body["end"]
