"""The post-race review: the result against the kept projection, then a recovery block."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from odeda.analytics import race_review as R
from odeda.api.server import create_app
from tests.conftest import add_calendar_race

RACE_DAY = "2027-01-15"
FORECAST = {
    "race": {"date": RACE_DAY},
    "time": {
        "distance_m": 21097.5,
        "adjusted": {"fast": 11838.7, "central": 12115.9, "slow": 12314.0},
        "basis": "followed",
    },
}


def _run(store, activity_id, day, metres, seconds):
    store.upsert("activities", ["activity_id"], {
        "activity_id": activity_id, "day": day, "start_time_local": f"{day}T07:35:00",
        "activity_type": "running", "activity_name": "Run", "distance_m": metres,
        "duration_s": seconds, "moving_time_s": seconds, "avg_hr": 165.0, "trimp": 90.0,
    })
    store.conn.commit()


class TestSnapshot:
    def test_keeps_the_range_before_race_day(self, store):
        R.snapshot_projection(store, FORECAST, date(2027, 1, 14))
        kept = R._projection(store, RACE_DAY)
        assert kept["central"] == 12115.9 and kept["taken"] == "2027-01-14"

    def test_a_later_day_replaces_an_earlier_one(self, store):
        R.snapshot_projection(store, FORECAST, date(2027, 1, 1))
        better = {**FORECAST, "time": {**FORECAST["time"], "adjusted": {
            "fast": 11700.0, "central": 12000.0, "slow": 12200.0}}}
        R.snapshot_projection(store, better, date(2027, 1, 10))
        assert R._projection(store, RACE_DAY)["central"] == 12000.0

    def test_race_day_and_after_are_never_kept(self, store):
        """That forecast would already know the result."""
        R.snapshot_projection(store, FORECAST, date(2027, 1, 15))
        R.snapshot_projection(store, FORECAST, date(2027, 1, 16))
        assert R._projection(store, RACE_DAY) is None

    def test_no_race_or_no_time_keeps_nothing(self, store):
        R.snapshot_projection(store, {"race": None, "time": None}, date(2027, 1, 1))
        R.snapshot_projection(store, {"race": FORECAST["race"], "time": None}, date(2027, 1, 1))
        assert store.scalar("SELECT COUNT(*) FROM app_settings WHERE key LIKE 'race_projection:%'") == 0


class TestVerdict:
    P = {"fast": 11838.7, "central": 12115.9, "slow": 12314.0}

    def test_inside(self):
        assert R.verdict(12000.0, self.P) == ("inside", pytest.approx(-115.9))

    def test_faster_than_the_fast_end(self):
        assert R.verdict(11700.0, self.P)[0] == "faster"

    def test_slower_than_the_slow_end(self):
        assert R.verdict(12400.0, self.P)[0] == "slower"


class TestRecovery:
    def test_a_half_is_a_week_with_two_days_off_running(self):
        block = R.recovery_block(21097.5, 30.0)
        # 21.1 km / 3 = 7 days; a third of that (2) with no running.
        assert block["days"] == 7 and block["rest_days"] == 2
        assert [d["kind"] for d in block["plan"][:2]] == ["rest", "rest"]
        assert all(d["km"] is None for d in block["plan"] if d["kind"] != "easy")

    def test_a_marathon_is_two_weeks(self):
        assert R.recovery_block(42195.0, 50.0)["days"] == 14

    def test_runs_are_sized_from_recent_weeks(self):
        low = R.recovery_block(21097.5, 20.0)["plan"]
        high = R.recovery_block(21097.5, 60.0)["plan"]
        top = lambda p: max(d["km"] or 0 for d in p)  # noqa: E731
        assert top(high) > top(low)

    def test_no_history_still_gives_a_block(self):
        assert R.recovery_block(21097.5, None)["days"] == 7


class TestReview:
    def test_no_race_is_empty(self, store):
        assert R.compute_review(store, date(2027, 1, 20))["race"] is None

    def test_result_against_the_kept_projection(self, store):
        add_calendar_race(store)
        R.snapshot_projection(store, FORECAST, date(2027, 1, 14))
        _run(store, "race", RACE_DAY, 21150.0, 12000.0)
        r = R.compute_review(store, date(2027, 1, 16))
        assert r["verdict"] == "inside" and r["delta_s"] == pytest.approx(-115.9)
        assert r["days_since"] == 1
        # 12 000 s / 21.15 km = 567.4 s/km = 9:27.
        assert r["lines"][0] == "Finished in 3:20:00, 9:27 /km."
        assert "Inside the range (3:17:19 to 3:25:14), 1:56 faster than the likely 3:21:56." in r["lines"]
        assert r["recovery"]["days"] == 7 and r["recovery_ends"] == "2027-01-22"

    def test_without_a_kept_projection_it_says_so_and_still_gives_recovery(self, store):
        add_calendar_race(store)
        _run(store, "race", RACE_DAY, 21150.0, 12000.0)
        r = R.compute_review(store, date(2027, 1, 16))
        assert r["verdict"] is None and r["projection"] is None
        assert "No projection was kept from before the race to compare with." in r["lines"]
        assert r["recovery"] is not None

    def test_a_warm_up_jog_is_not_the_race(self, store):
        add_calendar_race(store)
        _run(store, "jog", RACE_DAY, 2500.0, 900.0)
        r = R.compute_review(store, date(2027, 1, 16))
        assert r["result"] is None
        assert r["lines"][0].startswith("No run close to the race distance")

    def test_race_morning_before_the_start_is_empty(self, store):
        add_calendar_race(store)
        assert R.compute_review(store, date(2027, 1, 15))["race"] is None

    def test_the_review_leaves_after_three_weeks(self, store):
        add_calendar_race(store)
        _run(store, "race", RACE_DAY, 21150.0, 12000.0)
        assert R.compute_review(store, date(2027, 2, 5))["race"] is not None
        assert R.compute_review(store, date(2027, 2, 6))["race"] is None


def test_endpoint_is_empty_without_a_race(settings):
    with TestClient(create_app(settings)) as client:
        body = client.get("/api/race/review").json()
    assert body["race"] is None and body["lines"] == []
