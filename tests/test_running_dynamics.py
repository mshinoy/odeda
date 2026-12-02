"""Running power and dynamics: stored per sample, per lap and per run, never as zeros."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from odeda.api.server import create_app
from odeda.ingest import details as D
from odeda.ingest import laps as L
from odeda.ingest import running as R


def _details(with_dynamics: bool):
    keys = ["sumElapsedDuration", "sumDistance", "directHeartRate", "directSpeed"]
    if with_dynamics:
        keys += ["directPower", "directGroundContactTime", "directVerticalOscillation",
                 "directVerticalRatio", "directStrideLength", "directImpactLoadFactor",
                 "directAvailableStamina", "directGradeAdjustedSpeed"]
    rows = []
    for i in range(5):
        vals = [i * 5.0, i * 14.0, 140.0 + i, 2.8]
        if with_dynamics:
            vals += [250.0 + i, 270.0 + i, 7.0, 8.5, 82.0, 1.0, 100.0 - i * 4, 2.9]
        rows.append({"metrics": vals})
    return {"metricDescriptors": [{"key": k, "metricsIndex": n} for n, k in enumerate(keys)],
            "activityDetailMetrics": rows}


class TestStream:
    def test_dynamics_columns_are_stored(self):
        rows = D.normalize_details(_details(True), "a1")
        assert rows[0]["power_w"] == 250.0 and rows[0]["gct_ms"] == 270.0
        assert rows[4]["stamina_pct"] == 84.0 and rows[0]["gap_mps"] == 2.9
        assert rows[0]["vert_ratio"] == 8.5 and rows[0]["stride_cm"] == 82.0

    def test_a_watch_without_them_leaves_them_null_not_zero(self):
        rows = D.normalize_details(_details(False), "a1")
        for col in D.DYNAMICS_COLUMNS + ("power_w",):
            assert all(r[col] is None for r in rows), col

    def test_store_round_trip(self, store):
        store.upsert("activities", ["activity_id"], {
            "activity_id": "a1", "day": "2026-12-02", "start_time_local": "2026-12-02T21:00:00",
            "activity_type": "running", "activity_name": "Run"})
        D.store_samples(store, "a1", D.normalize_details(_details(True), "a1"))
        r = store.query("SELECT gct_ms, stamina_pct FROM activity_samples ORDER BY elapsed_s")
        assert [x["gct_ms"] for x in r][:2] == [270.0, 271.0] and r[-1]["stamina_pct"] == 84.0


ENTRY = {"activityId": 77, "avgPower": 248.0, "normPower": 273.0, "maxPower": 420.0,
         "avgGroundContactTime": 274.8, "avgVerticalOscillation": 6.89, "avgVerticalRatio": 8.47,
         "avgStrideLength": 81.85, "avgGradeAdjustedSpeed": 1.98, "activityTrainingLoad": 53.9,
         "trainingEffectLabel": "AEROBIC_BASE", "differenceBodyBattery": -8,
         "powerTimeInZone_1": 1398.1, "powerTimeInZone_2": 11.0, "powerTimeInZone_3": 0.0,
         "powerTimeInZone_4": 0.0, "powerTimeInZone_5": 0.0}


class TestSummary:
    def test_fields_are_read(self):
        row = R.normalize_summary(ENTRY)
        assert row["activity_id"] == "77" and row["norm_power_w"] == 273.0
        assert row["gct_ms"] == 274.8 and row["te_label"] == "AEROBIC_BASE"
        assert row["power_z1_s"] == 1398.1 and row["bb_change"] == -8

    def test_a_forerunner_entry_makes_no_row(self):
        old = {"activityId": 5, "avgStrideLength": 90.0, "avgHR": 150}
        assert R.normalize_summary(old) is None
        assert R.normalize_summary({}) is None and R.normalize_summary("x") is None

    def test_reparse_rebuilds_from_the_archive_and_is_idempotent(self, store):
        store.upsert("activities", ["activity_id"], {
            "activity_id": "77", "day": "2026-12-02", "start_time_local": "2026-12-02T21:00:00",
            "activity_type": "running", "activity_name": "Run"})
        store.store_raw("connect", "activities", "77", ENTRY)
        store.store_raw("connect", "activity_details", "77", _details(True))
        store.conn.commit()
        first = R.reparse(store)
        assert first == {"summaries": 1, "streams": 1, "laps": 0}
        assert store.scalar("SELECT COUNT(*) FROM activity_samples WHERE gct_ms IS NOT NULL") == 5
        assert R.reparse(store)["streams"] == 0  # already current: not rewritten


class TestLaps:
    def test_lap_dynamics(self):
        payload = {"lapDTOs": [{"lapIndex": 1, "startTimeGMT": "2026-12-02T18:12:39.0",
                                "duration": 354.0, "distance": 693.0, "averagePower": 240.0,
                                "normalizedPower": 270.0, "groundContactTime": 281.0,
                                "strideLength": 82.1, "verticalOscillation": 6.92,
                                "verticalRatio": 8.56}]}
        row = L.normalize_laps(payload, "77", "2026-12-02T18:12:39")[0]
        assert row["avg_power_w"] == 240.0 and row["gct_ms"] == 281.0 and row["vert_ratio"] == 8.56


class TestApi:
    def test_a_run_without_dynamics_has_no_running_block_and_no_empty_columns(self, seeded_db, seeded_store):
        client = TestClient(create_app(seeded_db))
        aid = seeded_store.scalar(
            "SELECT activity_id FROM v_activities_included WHERE activity_type = 'running' "
            "AND EXISTS (SELECT 1 FROM activity_samples s WHERE s.activity_id = activity_id) LIMIT 1")
        body = client.get(f"/api/activities/{aid}").json()
        assert body["running"] is None
        streams = client.get(f"/api/activities/{aid}/streams").json()
        for col in ("gct_ms", "stamina_pct", "vert_osc_cm", "gap_mps"):
            assert col not in streams

    def test_a_run_with_dynamics_returns_summary_stream_and_laps(self, settings, store):
        store.upsert("activities", ["activity_id"], {
            "activity_id": "77", "day": "2026-12-02", "start_time_local": "2026-12-02T21:00:00",
            "start_time_utc": "2026-12-02T18:00:00", "activity_type": "running",
            "activity_name": "Run", "distance_m": 6500.0, "duration_s": 3300.0})
        R.store_summary(store, ENTRY)
        D.store_samples(store, "77", D.normalize_details(_details(True), "77"))
        L.store_laps(store, "77", L.normalize_laps(
            {"lapDTOs": [{"lapIndex": 1, "startTimeGMT": "2026-12-02T18:00:00.0", "duration": 60.0,
                          "averagePower": 240.0, "groundContactTime": 281.0}]}, "77",
            "2026-12-02T18:00:00"))
        store.conn.commit()
        client = TestClient(create_app(settings))
        body = client.get("/api/activities/77").json()
        run = body["running"]
        assert run["norm_power_w"] == 273.0 and run["te_label"] == "AEROBIC_BASE"
        assert run["power_zone_s"][0] == 1398.1
        assert (run["stamina_start_pct"], run["stamina_end_pct"], run["stamina_min_pct"]) == (100.0, 84.0, 84.0)
        assert body["laps"][0]["avg_power_w"] == 240.0 and body["laps"][0]["gct_ms"] == 281.0
        streams = client.get("/api/activities/77/streams").json()
        assert streams["gct_ms"][0] == 270.0 and streams["power_w"][4] == 254.0
        assert len(streams["stamina_pct"]) == streams["sample_count"] == 5


class TestSyncWritesIt:
    def test_a_relist_writes_the_summary(self, store, settings):
        from odeda.ingest import backfill as B

        entry = {**ENTRY, "activityId": "77", "startTimeLocal": "2026-12-02 21:12:39",
                 "activityType": {"typeKey": "running"}, "distance": 6500.0, "duration": 3300.0}

        def fetch(path):
            return [entry] if "start=0" in path else None

        B.backfill_activities(store, fetch, B.Progress(store, "t", None))
        row = store.query("SELECT * FROM activity_running_summary WHERE activity_id = '77'")
        assert row and row[0]["norm_power_w"] == 273.0 and row[0]["power_z1_s"] == 1398.1


class TestAssistant:
    def test_activity_detail_and_series_carry_power_and_form(self, settings, store):
        from odeda.assistant import activity_tools as T

        store.upsert("activities", ["activity_id"], {
            "activity_id": "77", "day": "2026-12-02", "start_time_local": "2026-12-02T21:00:00",
            "start_time_utc": "2026-12-02T18:00:00", "activity_type": "running",
            "activity_name": "Run", "distance_m": 6500.0, "duration_s": 3300.0,
            "moving_time_s": 3300.0, "avg_hr": 134.0})
        R.store_summary(store, ENTRY)
        D.store_samples(store, "77", D.normalize_details(_details(True), "77"))
        store.conn.commit()
        d = T.activity_detail(store, {"activity_id": "77"})["power_and_form"]
        assert d["norm_power_w"] == 273.0 and d["stamina_end_pct"] == 84.0
        assert d["power_zone_minutes"][0] == pytest.approx(23.3, abs=0.1)
        s = T.activity_series(store, {"by": "month"})["periods"][-1]
        assert s["avg_power_w"] == 248.0 and s["runs_with_power_and_form"] == 1

    def test_a_run_without_them_says_none(self, seeded_store):
        from odeda.assistant import activity_tools as T

        d = T.activity_detail(seeded_store, {})
        assert d["power_and_form"] is None


def _run_samples(n=100, fade=0.0):
    """A stream of `n` running samples whose ground contact lengthens by `fade` over the run."""
    return [{"elapsed_s": i * 5.0, "gct_ms": 270.0 + fade * i / n, "vert_osc_cm": 7.0, "vert_ratio": 8.5,
             "stride_cm": 82.0 - fade / 10 * i / n, "power_w": 250.0} for i in range(n)]


class TestFormFade:
    def test_halves_are_compared_by_running_samples(self):
        from odeda.analytics import detail

        fade = {f["measure"]: f for f in detail.form_fade(_run_samples(100, fade=20.0))}
        assert fade["gct_ms"]["change_pct"] > 3.0 and fade["gct_ms"]["second_half"] > fade["gct_ms"]["first_half"]
        assert fade["vert_osc_cm"]["change_pct"] == 0.0 and fade["power_w"]["change_pct"] == 0.0
        assert fade["stride_cm"]["change_pct"] < 0

    def test_walk_breaks_do_not_count(self):
        from odeda.analytics import detail

        walk = [{"elapsed_s": 1000.0 + i, "gct_ms": None, "vert_osc_cm": None, "vert_ratio": None,
                 "stride_cm": None, "power_w": 150.0} for i in range(300)]
        fade = {f["measure"]: f for f in detail.form_fade(_run_samples(100) + walk)}
        assert fade["power_w"]["second_half"] == 250.0

    def test_too_little_running_says_nothing(self):
        from odeda.analytics import detail

        assert detail.form_fade(_run_samples(30)) is None
        assert detail.form_fade([]) is None


class TestWork:
    def test_kj_per_km(self):
        from odeda.analytics import detail

        assert detail.work_per_km_kj(250.0, 3000.0, 10000.0) == pytest.approx(75.0)
        assert detail.work_per_km_kj(None, 3000.0, 10000.0) is None
        assert detail.work_per_km_kj(250.0, 3000.0, 500.0) is None  # too short to mean anything

    def test_typical_needs_three_other_runs(self, store):
        from odeda.analytics import detail

        for n, p in enumerate((240.0, 250.0, 260.0), 1):
            store.upsert("activities", ["activity_id"], {
                "activity_id": f"r{n}", "day": f"2026-12-0{n}", "start_time_local": f"2026-12-0{n}T06:00:00",
                "activity_type": "running", "activity_name": "R", "distance_m": 10000.0,
                "moving_time_s": 3000.0, "duration_s": 3000.0})
            store.upsert("activity_running_summary", ["activity_id"], {"activity_id": f"r{n}", "avg_power_w": p})
        store.conn.commit()
        work = detail.work_per_km_kj(275.0, 3000.0, 10000.0)
        pct, peers = detail.work_vs_typical(store, "new", work)
        assert peers == 3 and pct == pytest.approx(10.0, abs=0.1)  # 82.5 vs a median of 75
        assert detail.work_vs_typical(store, "new", work, min_peers=4) == (None, 3)


class TestPowerJudgedLaps:
    def test_laps_carry_power_and_the_summary_shows_the_drift(self):
        from odeda.analytics import detail

        step = {"workout_index": 0, "step_index": 1, "intensity": "ACTIVE", "duration_type": "TIME",
                "duration_value": 240.0, "target_type": None, "target_value": None,
                "target_low": None, "target_high": None}
        laps = [{"lap_index": i, "intensity": "ACTIVE", "wkt_step_index": 1, "duration_s": 240.0,
                 "distance_m": 600.0, "avg_hr": 140, "avg_power_w": w, "gct_ms": 270.0 + i,
                 "avg_speed_mps": 2.5, "start_offset_s": 0.0}
                for i, w in ((1, 300.0), (2, 290.0), (3, 270.0))]
        judged = detail.judge_laps(laps, [step], [])
        assert judged[0]["avg_power_w"] == 300 and judged[1]["ground_contact_ms"] == 272
        summary = detail.adherence_summary(judged, [step])
        assert summary["hard_lap_power_w"] == 287
        assert summary["hard_lap_power_first_to_last_pct"] == -10.0

    def test_no_power_adds_nothing(self):
        from odeda.analytics import detail

        judged = detail.judge_laps([{"lap_index": 1, "intensity": "ACTIVE", "wkt_step_index": None,
                                     "duration_s": 60.0, "distance_m": 200.0, "avg_hr": 130}], [], [])
        assert "avg_power_w" not in judged[0]
        assert "hard_lap_power_w" not in detail.adherence_summary(judged, [])
