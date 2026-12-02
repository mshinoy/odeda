"""Garmin's run/walk stretches: stored, summarised, held against an intended pattern."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from odeda.analytics import runwalk as RW
from odeda.api.server import create_app
from odeda.assistant import activity_tools as T
from odeda.ingest import runwalk as R

T0 = datetime(2026, 12, 1, 18, 0, 0)


def _payload(pairs, run_s=240.0, walk_s=60.0, jitter=None, stand=True):
    """A typed-splits payload of `pairs` run/walk repeats (+ optional jitter per run)."""
    splits, t = [], T0
    for i in range(pairs):
        for kind, secs, speed in (("RWD_RUN", run_s + (jitter[i] if jitter else 0), 2.3),
                                  ("RWD_WALK", walk_s, 1.6)):
            splits.append({"type": kind, "startTimeGMT": t.strftime("%Y-%m-%dT%H:%M:%S.0"),
                           "duration": secs, "distance": secs * speed, "averageSpeed": speed,
                           "averageHR": 125.0 if kind == "RWD_RUN" else 110.0})
            t += timedelta(seconds=secs)
    if stand:
        splits.append({"type": "RWD_STAND", "startTimeGMT": t.strftime("%Y-%m-%dT%H:%M:%S.0"),
                       "duration": 5.0, "distance": 0.0, "averageSpeed": 0.0})
    splits.append({"type": "INTERVAL_ACTIVE", "startTimeGMT": T0.strftime("%Y-%m-%dT%H:%M:%S.0"),
                   "duration": 3000.0})
    return {"activityId": 1, "splits": splits}


def _rows(payload):
    return R.normalize(payload, "a1", "2026-12-01T18:00:00")


class TestNormalize:
    def test_keeps_run_walk_stand_in_order_with_offsets(self):
        rows = _rows(_payload(3))
        assert [r["split_type"] for r in rows][:4] == ["RWD_RUN", "RWD_WALK", "RWD_RUN", "RWD_WALK"]
        assert "INTERVAL_ACTIVE" not in {r["split_type"] for r in rows}
        assert rows[1]["start_offset_s"] == 240.0 and rows[2]["start_offset_s"] == 300.0
        assert [r["split_index"] for r in rows] == list(range(1, len(rows) + 1))

    def test_a_bad_payload_is_empty(self):
        assert R.normalize(None, "a", None) == [] and R.normalize({"splits": "x"}, "a", None) == []


class TestSummary:
    def test_the_pattern_and_the_shares(self):
        s = RW.summarize(_rows(_payload(8)))
        assert s["pattern"] == "4:00 run / 1:00 walk" and s["runs"] == 8 and s["walks"] == 8
        assert s["run_share_pct"] == 80 and s["runs_near_typical_pct"] == 100
        assert s["run_pace_s_per_km"] == round(1000 / 2.3) and s["walk_pace_s_per_km"] == round(1000 / 1.6)

    def test_drift_compares_first_third_with_last(self):
        jitter = [0, 0, 0, 0, -30, -30, -60, -60, -60]
        s = RW.summarize(_rows(_payload(9, jitter=jitter)))
        first, last = s["drift"]["run_seconds"]
        assert first == 240.0 and last == 180.0

    def test_not_a_run_walk_session(self):
        assert RW.summarize(_rows(_payload(1))) is None
        assert RW.summarize([]) is None


class TestFaithful:
    def test_all_held(self):
        out = RW.faithful(_rows(_payload(6)), 240, 60)
        assert out["held_pct"] == 100 and out["off_pattern"] == [] and out["runs_held"] == "6 of 6"

    def test_names_the_stretches_that_missed(self):
        out = RW.faithful(_rows(_payload(6, jitter=[0, 0, -90, 0, 0, 0])), 240, 60)
        assert out["off_pattern"] == [{"stretch": 5, "kind": "run", "seconds": 150, "intended_s": 240, "off_by_s": -90}]
        assert out["runs_held"] == "5 of 6" and out["walks_held"] == "5 of 5" and out["stretches_held"] == 10

    def test_the_last_stretch_is_not_counted_against_you(self):
        rows = _rows(_payload(2, stand=False))
        rows[-1]["duration_s"] = 20.0  # the walk was cut by the end of the run
        out = RW.faithful(rows, 240, 60)
        assert out["held_pct"] == 100 and out["last_stretch"] == {"kind": "walk", "seconds": 20}

    def test_refuses_nonsense(self):
        assert RW.faithful(_rows(_payload(3)), 0, 60) is None


def _activity(store, aid="a1", kind="running", day="2026-12-01"):
    store.upsert("activities", ["activity_id"], {
        "activity_id": aid, "day": day, "start_time_local": f"{day}T21:00:00",
        "start_time_utc": f"{day}T18:00:00", "activity_type": kind, "activity_name": "Run",
        "distance_m": 6000.0, "duration_s": 3000.0, "moving_time_s": 3000.0})


class TestStore:
    def test_sync_archives_even_nothing_and_does_not_ask_twice(self, store):
        _activity(store)
        store.conn.commit()
        assert R.activities_missing(store) == ["a1"]
        calls = []

        def fetch(path):
            calls.append(path)
            return None

        assert R.sync_activity(store, "a1", fetch)["stretches"] == 0
        assert R.activities_missing(store) == [] and calls == ["/activity-service/activity/a1/typedsplits"]

    def test_only_runs_are_asked_about(self, store):
        _activity(store, "r", "running")
        _activity(store, "c", "cycling")
        _activity(store, "t", "treadmill_running")
        store.conn.commit()
        assert set(R.activities_missing(store)) == {"r", "t"}

    def test_reparse_rebuilds_from_the_archive(self, store):
        _activity(store)
        R.sync_activity(store, "a1", lambda p: _payload(4))
        store.conn.execute("DELETE FROM activity_run_walk")
        store.conn.commit()
        assert R.reparse(store) == 1
        assert store.scalar("SELECT COUNT(*) FROM activity_run_walk WHERE split_type = 'RWD_RUN'") == 4


class TestSurfaces:
    @pytest.fixture()
    def loaded(self, settings, store):
        _activity(store)
        R.sync_activity(store, "a1", lambda p: _payload(8, jitter=[0, 0, 0, 0, 0, -60, -60, -60]))
        store.conn.commit()
        return store

    def test_the_activity_detail_carries_it(self, settings, loaded):
        body = TestClient(create_app(settings)).get("/api/activities/a1").json()
        assert body["run_walk"]["pattern"] == "4:00 run / 1:00 walk"
        assert body["run_walk"]["stretches"][0] == {"kind": "run", "seconds": 240, "pace_s_per_km": 435, "hr": 125}

    def test_a_run_without_it_has_none(self, seeded_db, seeded_store):
        aid = seeded_store.scalar("SELECT activity_id FROM v_activities_included LIMIT 1")
        assert TestClient(create_app(seeded_db)).get(f"/api/activities/{aid}").json()["run_walk"] is None

    def test_assistant_answers_was_i_faithful(self, loaded):
        out = T.run_walk(loaded, {"activity_id": "a1", "run_seconds": 240, "walk_seconds": 60})
        assert out["pattern"] == "4:00 run / 1:00 walk"
        assert out["against_intended"]["runs_held"] == "5 of 8"  # three runs cut to 3:00 missed 4:00 by 25%
        asked = T.run_walk(loaded, {"activity_id": "a1"})
        assert "hint" in asked and "against_intended" not in asked

    def test_assistant_says_so_when_nothing_is_stored(self, seeded_store):
        out = T.run_walk(seeded_store, {})
        assert out["pattern"] is None and "Sync" in out["note"]

    def test_history_lists_sessions(self, loaded):
        out = T.run_walk_history(loaded, {})
        assert [s["id"] for s in out["sessions"]] == ["a1"]
        assert out["sessions"][0]["run_seconds_first_to_last_third"] == [240.0, 180.0]


class TestBackfillFetchesIt:
    def test_laps_phase_includes_run_walk(self, store, settings):
        from odeda.ingest import backfill as B

        _activity(store)
        store.upsert("activity_samples", ["activity_id", "elapsed_s"], {"activity_id": "a1", "elapsed_s": 0.0})
        store.conn.commit()

        def fetch(path):
            return _payload(3) if path.endswith("/typedsplits") else None

        out = B.backfill_laps(store, fetch, B.Progress(store, "t", None))
        assert out["run_walk"] == 1 and out["run_walk_missing"] == 0


class TestWorkoutLapsWin:
    def test_the_assistant_is_told_to_trust_recorded_laps(self, settings, store):
        from odeda.ingest import laps as L

        _activity(store)
        R.sync_activity(store, "a1", lambda p: _payload(8))
        L.store_laps(store, "a1", L.normalize_laps(
            {"lapDTOs": [{"lapIndex": 1, "startTimeGMT": "2026-12-01T18:00:00.0", "duration": 240.0,
                          "distance": 550.0, "intensityType": "ACTIVE", "wktStepIndex": 1}]},
            "a1", "2026-12-01T18:00:00"))
        store.conn.commit()
        out = T.run_walk(store, {"activity_id": "a1"})
        assert "activity_intervals" in out["caution"]
        assert "caution" not in T.run_walk(_without_laps(store), {"activity_id": "a1"})


def _without_laps(store):
    store.conn.execute("DELETE FROM activity_laps")
    store.conn.commit()
    return store
