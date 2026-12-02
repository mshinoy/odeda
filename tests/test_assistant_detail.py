"""The assistant's detail functions: one activity in full, its intervals, how measures change over
time, recovery, the race, and a guarded query. Pure maths on hand-built streams first, then the
functions over the seeded (synthetic) history, never real data."""

from __future__ import annotations

import json

import pytest

from odeda.analytics import detail as D
from odeda.assistant import query_tools as Q
from odeda.assistant import tools as A


def ok(store, name, **args):
    out = A.call(store, name, args)
    assert "error" not in out, out
    return out["result"]


def err(store, name, **args):
    out = A.call(store, name, args)
    assert "error" in out, out
    return out["error"]


def stream(parts, hz=5.0):
    """Samples from [(seconds, metres_per_second, hr), ...], one every `hz` seconds."""
    rows, t, d = [], 0.0, 0.0
    for seconds, speed, hr in parts:
        for _ in range(int(seconds / hz)):
            rows.append({"elapsed_s": t, "distance_m": d, "hr": hr, "speed_mps": speed, "cadence_spm": 80})
            t += hz
            d += speed * hz
    return rows


class TestKmSplits:
    def test_a_kilometre_is_moving_time_only(self):
        # 1 km at 4 m/s (250 s), a 60 s stop, then another km at 4 m/s.
        rows = stream([(260, 4.0, 140), (60, 0.0, 120), (260, 4.0, 150)])
        splits = D.km_splits(rows)
        assert [s["km"] for s in splits] == [1, 2]
        assert splits[1]["seconds"] == pytest.approx(250, abs=6)  # the stop is not in the 2nd km


class TestLapsAgainstTheWorkout:
    STEP = {"step_index": 1, "intensity": "ACTIVE", "duration_type": "TIME", "duration_value": 240.0,
            "target_type": "SPEED", "target_value": None, "target_low": 2.8, "target_high": 3.2}

    def lap(self, speed, seconds=240.0, start=0.0):
        return {"lap_index": 1, "start_offset_s": start, "duration_s": seconds, "distance_m": speed * seconds,
                "intensity": "ACTIVE", "wkt_step_index": 1, "avg_hr": 150.0, "max_hr": 160.0,
                "avg_speed_mps": speed, "avg_cadence_spm": 160.0}

    def test_on_target_and_held_length(self):
        rows = stream([(240, 3.0, 150)])
        (j,) = D.judge_laps([self.lap(3.0)], [self.STEP], rows)
        assert j["side"] == "in" and j["against_target"] == "on target"
        assert j["held_planned_length"] is True and j["in_range_pct"] == 100
        assert j["target"] == "5:12-5:57 /km" and j["planned"] == "4:00"

    def test_too_slow_says_by_how_much_in_pace(self):
        rows = stream([(240, 2.4, 150)])
        (j,) = D.judge_laps([self.lap(2.4)], [self.STEP], rows)
        assert j["side"] == "low" and j["against_target"].endswith("/km slow")
        assert j["in_range_pct"] == 0

    def test_a_short_rep_did_not_hold_the_plan(self):
        (j,) = D.judge_laps([self.lap(3.0, seconds=200.0)], [self.STEP], stream([(200, 3.0, 150)]))
        assert j["held_planned_length"] is False

    def test_a_lap_with_no_step_is_listed_without_a_target(self):
        lap = {**self.lap(3.0), "wkt_step_index": None}
        (j,) = D.judge_laps([lap], [self.STEP], [])
        assert "target" not in j and j["pace"]

    def test_repeats_count_the_reps_the_plan_meant(self):
        steps = [
            {"step_index": 1, "intensity": "ACTIVE", "duration_type": "TIME", "duration_value": 240.0},
            {"step_index": 2, "intensity": "REST", "duration_type": "TIME", "duration_value": 60.0},
            {"step_index": 3, "intensity": "ACTIVE", "duration_type": "REPEAT_UNTIL_STEPS_CMPLT",
             "duration_value": 1, "target_value": 5},
        ]
        assert D.planned_count(steps, 1) == 5 and D.planned_count(steps, 2) == 5
        assert D.adherence_summary([], steps)["planned_hard_reps"] == 5


class TestEffortsInTheStream:
    def test_a_run_walk_is_found_with_its_rhythm(self):
        parts = []
        for _ in range(5):
            parts += [(240, 3.0, 150), (60, 1.2, 130)]
        found = D.find_efforts(stream(parts))
        assert found["has_efforts"] and found["fast_count"] == 5
        assert found["typical_fast_seconds"] == pytest.approx(240, abs=15)
        assert found["typical_slow_seconds"] == pytest.approx(60, abs=15)
        assert len(found["fast_seconds_in_order"]) == 5 and found["fast_pace_spread"] < 0.05

    def test_a_steady_run_has_no_efforts(self):
        found = D.find_efforts(stream([(1800, 2.8, 145)]))
        assert found["has_efforts"] is False and "steady" in found["why"]

    def test_a_tiny_recording_is_said_to_be_too_short(self):
        assert D.find_efforts(stream([(20, 3.0, 140)]))["has_efforts"] is False

    def test_a_speed_stream_that_is_missing_still_works_from_distance(self):
        rows = stream([(240, 3.0, 150), (60, 1.2, 130)] * 4)
        for r in rows:
            r["speed_mps"] = None
        assert D.find_efforts(rows)["fast_count"] == 4


def add_run(store, aid, day, km=5.0, minutes=30.0, hr=145, laps=False, steps=False, parts=None):
    store.conn.execute(
        "INSERT INTO activities (activity_id, day, start_time_local, activity_type, activity_name, distance_m, "
        "duration_s, moving_time_s, avg_hr, max_hr) VALUES (?, ?, ?, 'running', 'Run', ?, ?, ?, ?, 170)",
        (aid, day, f"{day}T06:00:00", km * 1000, minutes * 60, minutes * 60, hr),
    )
    rows = stream(parts or [(minutes * 60, km * 1000 / (minutes * 60), hr)])
    store.conn.executemany(
        "INSERT INTO activity_samples (activity_id, elapsed_s, distance_m, hr, speed_mps) VALUES (?, ?, ?, ?, ?)",
        [(aid, r["elapsed_s"], r["distance_m"], r["hr"], r["speed_mps"]) for r in rows],
    )
    if steps:
        store.conn.execute(
            "INSERT INTO activity_workout_steps (activity_id, workout_index, step_index, intensity, duration_type, "
            "duration_value, target_type, target_low, target_high) VALUES (?, 0, 1, 'ACTIVE', 'TIME', 240, 'SPEED', 2.8, 3.2)",
            (aid,),
        )
    if laps:
        for i in range(3):
            store.conn.execute(
                "INSERT INTO activity_laps (activity_id, lap_index, start_offset_s, duration_s, distance_m, intensity, "
                "wkt_step_index, avg_hr, avg_speed_mps) VALUES (?, ?, ?, 240, ?, 'ACTIVE', 1, 150, ?)",
                (aid, i, i * 240.0, 3.0 * 240 if i < 2 else 2.0 * 240, 3.0 if i < 2 else 2.0),
            )
    store.conn.commit()


class TestOneActivity:
    def test_the_latest_run_in_full(self, seeded_store):
        latest = ok(seeded_store, "find_activities", limit=1)["activities"][0]
        d = ok(seeded_store, "activity_detail")
        assert d["activity"]["id"] == latest["id"]
        assert d["activity"]["pace_s_per_km"] and "context" in d and "plan_session" in d
        assert isinstance(d["km_splits"], list) and d["laps_recorded"] >= 0
        json.dumps(d)

    def test_a_named_activity_and_an_unknown_one(self, seeded_store):
        first = ok(seeded_store, "find_activities", sort="longest", limit=1)["activities"][0]
        assert ok(seeded_store, "activity_detail", activity_id=first["id"])["activity"]["id"] == first["id"]
        assert "no activity" in err(seeded_store, "activity_detail", activity_id="nope")

    def test_it_says_when_the_second_half_slowed(self, store):
        add_run(store, "x1", "2026-11-01", km=6.0, minutes=36.0,
                parts=[(900, 3.0, 140), (900, 2.4, 150)])
        pacing = ok(store, "activity_detail", activity_id="x1")["pacing"]
        assert pacing["second_half_slower_by_s_per_km"] > 30

    def test_laps_judged_against_the_workout(self, store):
        add_run(store, "w1", "2026-11-02", km=2.0, minutes=12.0, laps=True, steps=True,
                parts=[(480, 3.0, 150), (240, 2.0, 150)])
        r = ok(store, "activity_intervals", activity_id="w1")
        assert r["kind"] == "structured workout"
        assert r["summary"]["laps_on_target"] == 2 and r["summary"]["too_slow_or_low"] == 1
        hist = ok(store, "interval_history", start="2026-01-01", end="2026-12-31")
        assert hist["overall"]["laps_with_target"] == 3 and hist["workouts"][0]["id"] == "w1"

    def test_no_workout_means_intervals_are_read_from_the_stream(self, store):
        parts = []
        for _ in range(4):
            parts += [(240, 3.0, 150), (60, 1.2, 130)]
        add_run(store, "r1", "2026-11-03", km=4.7, minutes=20.0, parts=parts)
        r = ok(store, "activity_intervals", activity_id="r1")
        assert r["kind"] == "found in the stream" and r["found"]["fast_count"] == 4
        assert "no structured workout" in r["how"]

    def test_a_steady_run_has_no_intervals(self, store):
        add_run(store, "s1", "2026-11-04", km=5.0, minutes=30.0)
        assert ok(store, "activity_intervals", activity_id="s1")["kind"] == "no intervals"

    def test_similar_runs_rank_this_one(self, store):
        for i in range(6):
            add_run(store, f"p{i}", f"2026-10-{i + 1:02d}", km=5.0, minutes=30.0 + i, hr=145)
        add_run(store, "me", "2026-11-01", km=5.0, minutes=27.0, hr=145)
        r = ok(store, "similar_activities", activity_id="me")
        assert r["this_pace_rank"].startswith("1 of 7")
        assert r["at_same_heart_rate"]["runs"] == 6
        assert r["typical"]["median_pace_s_per_km"] > r["this"]["pace_s_per_km"]

    def test_few_similar_runs_is_said(self, store):
        add_run(store, "a", "2026-10-01")
        add_run(store, "b", "2026-11-01")
        assert "only 1" in ok(store, "similar_activities", activity_id="b")["thin_data"]


class TestMeasuresOverTime:
    def test_a_series_by_month_with_an_effort_filter(self, store):
        add_run(store, "e1", "2026-01-05", km=5.0, minutes=30.0, hr=140)
        add_run(store, "e2", "2026-01-20", km=5.0, minutes=29.0, hr=141)
        add_run(store, "e3", "2026-02-10", km=5.0, minutes=27.0, hr=140)
        add_run(store, "hard", "2026-02-12", km=5.0, minutes=24.0, hr=170)
        r = ok(store, "activity_series", by="month", min_hr=130, max_hr=150)
        assert [p["period"] for p in r["periods"]] == ["2026-01", "2026-02"]
        assert r["periods"][0]["sessions"] == 2 and r["periods"][1]["sessions"] == 1  # the hard one is out
        assert r["periods"][1]["pace_s_per_km"] < r["periods"][0]["pace_s_per_km"]
        assert r["filters"] == {"min_hr": 130, "max_hr": 150}

    def test_periods_are_capped_and_say_so(self, store):
        for i in range(70):
            add_run(store, f"w{i}", f"{2025 + i // 52}-{(i % 12) + 1:02d}-{(i % 27) + 1:02d}")
        r = ok(store, "activity_series", by="week")
        assert len(r["periods"]) <= 60

    def test_zone_mix_says_how_much_was_easy(self, store):
        add_run(store, "z1", "2026-03-01")
        for zone, seconds in ((1, 600), (2, 600), (3, 300), (4, 300)):
            store.conn.execute("INSERT INTO activity_hr_zones VALUES ('z1', ?, ?)", (zone, seconds))
        store.conn.commit()
        (p,) = ok(store, "hr_zone_mix", by="month")["periods"]
        assert p["easy_share_pct"] == 67.0 and p["total_minutes"] == 30.0


class TestRecoveryAndBody:
    def test_recovery_by_day_and_week(self, seeded_store):
        last = ok(seeded_store, "overview")["activities"]["last_day"]
        days = ok(seeded_store, "recovery_detail", end=last)
        assert days["days_with_data"] > 0 and len(days["series"]) <= 60
        from datetime import date, timedelta

        start = (date.fromisoformat(last) - timedelta(days=60)).isoformat()
        weeks = ok(seeded_store, "recovery_detail", by="week", start=start, end=last)
        assert weeks["series"] and "week_of" in weeks["series"][0]

    def test_readiness_and_body(self, seeded_store):
        assert 0 <= ok(seeded_store, "readiness_now")["score"] <= 100
        b = ok(seeded_store, "body_trend")
        assert b["has_data"] and b["monthly"]

    def test_gear_routes_and_habits_run_on_a_quiet_store(self, seeded_store):
        assert "gear" in ok(seeded_store, "gear_status")
        assert "routes" in ok(seeded_store, "routes_summary")
        assert len(ok(seeded_store, "habits")["weekday"]) == 7
        assert "no route" in err(seeded_store, "routes_summary", route_id=999999)

    def test_the_race_and_the_plan_ahead(self, seeded_store, seeded_db, tmp_path):
        import sqlite3

        from odeda.db.store import Store
        from tests.conftest import add_calendar_race

        # The seeded database is shared by the whole session: the race goes into a copy.
        conn = sqlite3.connect(tmp_path / "copy.db")
        seeded_store.conn.backup(conn)
        conn.row_factory = sqlite3.Row
        store = Store(conn, seeded_db)
        add_calendar_race(store)
        r = ok(store, "race_outlook")
        assert r["race"]["name"].startswith("Ooredoo") and "against_plan" in r
        assert "sessions" in ok(store, "plan_upcoming", days=30)
        json.dumps(r)
        conn.close()


class TestTheGuardedQuery:
    def test_a_select_runs_and_returns_columns_and_rows(self, seeded_store):
        r = ok(seeded_store, "run_query",
               sql="SELECT activity_type, COUNT(*) AS n FROM v_activities_included GROUP BY 1 ORDER BY n DESC")
        assert r["columns"] == ["activity_type", "n"] and r["rows"] and r["truncated"] is False

    def test_a_with_clause_is_a_select(self, seeded_store):
        r = ok(seeded_store, "run_query", sql="WITH x AS (SELECT 1 AS a) SELECT a FROM x")
        assert r["rows"] == [[1]]

    @pytest.mark.parametrize("sql", [
        "INSERT INTO sleep (day) VALUES ('2030-01-01')", "UPDATE body_composition SET weight_kg = 1",
        "DELETE FROM activities", "DROP TABLE activities", "PRAGMA table_info(sleep)",
        "ATTACH DATABASE '/tmp/x.db' AS x", "SELECT 1; SELECT 2",
    ])
    def test_nothing_but_one_select_is_accepted(self, seeded_store, sql):
        before = seeded_store.scalar("SELECT total_changes()")
        assert "error" in A.call(seeded_store, "run_query", {"sql": sql})
        assert seeded_store.scalar("SELECT total_changes()") == before

    @pytest.mark.parametrize("sql", [
        "SELECT lat FROM activity_samples", "SELECT lon FROM activity_weather", "SELECT points FROM routes",
        "SELECT start_lat FROM routes", "SELECT * FROM raw_documents", "SELECT value FROM app_settings",
        "SELECT * FROM sessions", "SELECT * FROM sqlite_master", "SELECT * FROM sync_status",
        "SELECT * FROM activity_samples",
    ])
    def test_positions_and_private_tables_cannot_be_read(self, seeded_store, sql):
        assert "not allowed to read" in err(seeded_store, "run_query", sql=sql)

    def test_a_refused_query_leaves_the_connection_normal(self, seeded_store):
        err(seeded_store, "run_query", sql="SELECT * FROM raw_documents")
        assert seeded_store.scalar("SELECT COUNT(*) FROM raw_documents") >= 0  # the guard is off again
        seeded_store.conn.execute("CREATE TEMP TABLE t (a)")  # and writes by the app still work

    def test_an_endless_query_is_stopped(self, seeded_store, monkeypatch):
        monkeypatch.setattr(Q, "QUERY_SECONDS", 0.2)
        e = err(seeded_store, "run_query",
                sql="WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c) SELECT COUNT(*) FROM c WHERE x < 1000000000")
        assert "took longer" in e

    def test_rows_are_capped_and_say_so(self, seeded_store):
        r = ok(seeded_store, "run_query", sql="WITH RECURSIVE c(x) AS (SELECT 1 UNION ALL SELECT x + 1 FROM c WHERE x < 500) SELECT x FROM c")
        assert r["row_count"] == Q.MAX_QUERY_ROWS and r["truncated"] is True

    def test_the_dictionary_lists_columns_but_not_positions(self, seeded_store):
        d = ok(seeded_store, "describe_data")
        tables = {t["table"]: t for t in d["tables"]}
        assert "distance_m" in tables["v_activities_included"]["columns"]
        assert "lat" not in tables["activity_samples"]["columns"] and "points" not in tables["routes"]["columns"]
        assert "raw_documents" not in tables
        one = ok(seeded_store, "describe_data", table="sleep")
        assert one["tables"][0]["rows"] >= 0
        assert "one of" in err(seeded_store, "describe_data", table="raw_documents")


class TestTheWholeKit:
    def test_every_function_is_described_and_sends_as_json(self, seeded_store):
        assert len(A.TOOLS) >= 26
        for s in A.specs():
            assert len(s["description"]) > 30, s["name"]
        for name in A.TOOLS:
            args = {"sql": "SELECT 1"} if name == "run_query" else {}
            args = {"metric": "weight_kg"} if name == "health_trend" else args
            args = {"distance_m": 5000} if name == "efforts_over_time" else args
            args = ({"a_start": "2025-01-01", "a_end": "2025-03-31", "b_start": "2025-04-01", "b_end": "2025-06-30"}
                    if name == "compare_periods" else args)
            out = A.call(seeded_store, name, args)
            assert "error" not in out, (name, out)
            json.dumps(out)

    def test_no_function_writes(self, seeded_store):
        before = seeded_store.scalar("SELECT total_changes()")
        for name in A.TOOLS:
            args = {"sql": "SELECT 1"} if name == "run_query" else {}
            args = {"metric": "weight_kg"} if name == "health_trend" else args
            args = {"distance_m": 5000} if name == "efforts_over_time" else args
            args = ({"a_start": "2025-01-01", "a_end": "2025-03-31", "b_start": "2025-04-01", "b_end": "2025-06-30"}
                    if name == "compare_periods" else args)
            A.call(seeded_store, name, args)
        assert seeded_store.scalar("SELECT total_changes()") == before
