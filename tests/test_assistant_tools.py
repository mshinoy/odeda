"""The assistant's functions: each returns finished numbers from the data, validates what it is
asked, and never writes. Run over the seeded (synthetic) history, never real data."""

from __future__ import annotations

import json

import pytest

from odeda.assistant import tools as A


def ok(store, name, **args):
    out = A.call(store, name, args)
    assert "error" not in out, out
    return out["result"]


class TestTheList:
    def test_every_tool_is_described_for_a_model(self):
        specs = A.specs()
        assert len(specs) == len(A.TOOLS) >= 10
        for s in specs:
            assert s["description"] and s["parameters"]["type"] == "object"

    def test_every_result_can_be_sent_as_json(self, seeded_store):
        for name in A.TOOLS:
            args = {"metric": "weight_kg"} if name == "health_trend" else {}
            if name == "run_query":
                args = {"sql": "SELECT 1"}
            if name == "efforts_over_time":
                args = {"distance_m": 5000}
            if name == "compare_periods":
                args = {"a_start": "2025-01-01", "a_end": "2025-03-31",
                        "b_start": "2025-04-01", "b_end": "2025-06-30"}
            out = A.call(seeded_store, name, args)
            assert "error" not in out, out
            json.dumps(out)  # no dates or Decimals left unserialisable

    def test_a_tool_writes_nothing(self, seeded_store):
        before = seeded_store.scalar("SELECT total_changes()")
        for name in ("overview", "weekly_summary", "personal_bests", "weather_effect",
                     "load_status", "plan_status", "find_activities"):
            A.call(seeded_store, name, {})
        assert seeded_store.scalar("SELECT total_changes()") == before


class TestCalling:
    def test_a_bad_call_comes_back_as_an_error_not_an_exception(self, seeded_store):
        assert "no such tool" in A.call(seeded_store, "drop_tables")["error"]
        assert "required" in A.call(seeded_store, "efforts_over_time", {})["error"]
        assert "one of" in A.call(seeded_store, "efforts_over_time", {"distance_m": 7})["error"]
        assert "unknown argument" in A.call(seeded_store, "overview", {"sql": "x"})["error"]
        assert "whole number" in A.call(seeded_store, "weekly_summary", {"weeks": 2.5})["error"]
        assert "at most" in A.call(seeded_store, "weekly_summary", {"weeks": 9999})["error"]
        assert "date" in A.call(seeded_store, "personal_bests", {"since": "last year"})["error"]

    def test_a_bug_inside_a_tool_is_an_error_result_too(self, seeded_store, monkeypatch):
        from dataclasses import replace

        def broken(store, args):
            raise RuntimeError("boom with /secret/path in it")

        monkeypatch.setitem(A.TOOLS, "overview", replace(A.TOOLS["overview"], run=broken))
        out = A.call(seeded_store, "overview")
        assert out["tool"] == "overview"
        assert "RuntimeError" in out["error"]
        assert "/secret/path" not in out["error"]  # the detail goes to the log, not the model

    def test_the_bounds_hold(self, seeded_store):
        assert len(ok(seeded_store, "find_activities", limit=25)["activities"]) <= 25


class TestWhatTheyAnswer:
    def test_overview(self, seeded_store):
        o = ok(seeded_store, "overview")
        assert o["activities"]["count"] > 50 and o["activities"]["first_day"] < o["activities"]["last_day"]
        assert any(s["sport"] == "running" for s in o["by_sport"])

    def test_weekly_summary_is_the_report_the_page_uses(self, seeded_store):
        rows = ok(seeded_store, "weekly_summary", weeks=8)["weeks"]
        assert len(rows) == 8 and {"run_km", "rhr", "sleep_h"} <= set(rows[0])

    def test_efforts_over_time_gives_one_row_per_year(self, seeded_store):
        years = ok(seeded_store, "efforts_over_time", distance_m=5000)["years"]
        assert years and all(y["best_s"] > 0 and y["pace_s_per_km"] for y in years)
        assert [y["year"] for y in years] == sorted(y["year"] for y in years)

    def test_personal_bests_match_the_performance_page(self, seeded_store):
        from odeda.analytics import performance as perf

        assert ok(seeded_store, "personal_bests")["bests"] == perf.personal_bests(seeded_store)

    def test_health_trend_is_monthly(self, seeded_store):
        months = ok(seeded_store, "health_trend", metric="weight_kg", months=6)["months"]
        assert 0 < len(months) <= 6 and all(30 < m["avg"] < 200 for m in months)

    def test_find_activities_sorts_and_filters(self, seeded_store):
        longest = ok(seeded_store, "find_activities", sort="longest", limit=5)["activities"]
        assert [a["km"] for a in longest] == sorted((a["km"] for a in longest), reverse=True)
        short = ok(seeded_store, "find_activities", max_km=6, min_km=4, limit=25)["activities"]
        assert short and all(4 <= a["km"] <= 6 for a in short)

    def test_load_status_and_plan_status(self, seeded_store):
        assert {"ctl", "atl", "tsb"} <= set(ok(seeded_store, "load_status")["current"])
        assert "recent_weeks" in ok(seeded_store, "plan_status")


class TestComparePeriods:
    def _run(self, store, day, km, minutes, hr=150):
        store.conn.execute(
            "INSERT INTO activities (activity_id, day, start_time_local, activity_type, distance_m, "
            "duration_s, moving_time_s, avg_hr) VALUES (?, ?, ?, 'running', ?, ?, ?, ?)",
            (f"c{day}", day, f"{day}T06:00:00", km * 1000.0, minutes * 60.0, minutes * 60.0, hr),
        )

    def _weight(self, store, day, kg):
        store.conn.execute("INSERT INTO daily_wellness (day, resting_hr) VALUES (?, 52)", (day,))
        store.conn.execute("INSERT INTO body_composition (day, weight_kg) VALUES (?, ?)", (day, kg))

    def test_it_says_what_moved_between_two_periods(self, store):
        # A year ago: 5 km in 25 min at 150 bpm, 70 kg. Now: 5 km in 30 min at 150 bpm, 78 kg.
        for i in range(6):
            self._run(store, f"2025-03-{i + 1:02d}", 5, 25)
            self._run(store, f"2026-03-{i + 1:02d}", 5, 30)
        for day, kg in (("2025-03-01", 70.0), ("2025-03-10", 70.0), ("2025-03-20", 70.0),
                        ("2026-03-01", 78.0), ("2026-03-10", 78.0), ("2026-03-20", 78.0)):
            self._weight(store, day, kg)
        store.conn.commit()
        r = ok(store, "compare_periods", a_start="2025-03-01", a_end="2025-03-31",
               b_start="2026-03-01", b_end="2026-03-31")
        change = {c["measure"]: c for c in r["changes"]}
        assert change["avg_pace_s_per_km"]["a"] == 300.0 and change["avg_pace_s_per_km"]["b"] == 360.0
        assert change["weight_kg"]["change"] == 8.0
        # Same heart rate, slower: efficiency fell, so it is not just an easier effort.
        assert change["efficiency_m_per_min_per_bpm"]["change"] < 0
        assert change["avg_hr"]["change"] == 0.0
        assert r["thin_data"] == []

    def test_it_says_when_the_data_is_thin(self, store):
        self._run(store, "2025-03-01", 5, 25)
        store.conn.commit()
        r = ok(store, "compare_periods", a_start="2025-03-01", a_end="2025-03-31",
               b_start="2026-03-01", b_end="2026-03-31")
        assert any("period B has 0" in t for t in r["thin_data"])
        assert {c["measure"]: c for c in r["changes"]}["avg_pace_s_per_km"]["change"] is None

    def test_another_sport_is_compared_on_its_own_activities(self, store):
        assert ok(store, "compare_periods", a_start="2025-01-01", a_end="2025-01-31",
                  b_start="2025-02-01", b_end="2025-02-28", sport="cycling")["a"]["sessions"] == 0
