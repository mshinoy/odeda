"""The catch-up path to race day (T168). Values are worked out by hand in the comments."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from odeda.analytics import catchup
from odeda.analytics import plan as plan_mod
from odeda.api.server import create_app
from odeda.assistant import tools as assistant_tools
from tests.conftest import add_calendar_race

TODAY = date(2026, 12, 10)  # a Thursday; this week is Mon 7 Dec, the race week Mon 11 Jan
RACE = {"name": "Doha Half", "date": "2027-01-15", "start_local": None, "timezone": "Asia/Qatar",
        "distance_m": 21097.5}
#: Mondays of the five build weeks, then race week.
MONDAYS = ["2026-12-07", "2026-12-14", "2026-12-21", "2026-12-28", "2027-01-04"]
LONGS = [11.3, 12.9, 14.5, 16.1, 17.7]  # the plan's long runs, as Higdon builds them


def run(day: str, km: float, kind: str = "easy", verdict: str = "upcoming",
        alt_cross: bool = False, optional: bool = False) -> plan_mod.Judged:
    planned = plan_mod.PlannedDay(
        day=day, sport="running", kind=kind, min_m=km * 1000, max_m=km * 1000,
        optional=optional, title=f"{kind} {km}", alt_cross=alt_cross,
    )
    return plan_mod.Judged(planned=planned, verdict=verdict)


def plan_weeks(longs=LONGS, race_week=True) -> list[plan_mod.Judged]:
    """Each build week: a long run (Fri), two 8 km easy runs and a 4 km "or cross" run, so the
    week asks long + 20 km."""
    out = []
    for monday, long_km in zip(MONDAYS, longs):
        d = date.fromisoformat(monday)
        out += [
            run((d + timedelta(days=1)).isoformat(), 8.0),
            run((d + timedelta(days=3)).isoformat(), 8.0),
            run((d + timedelta(days=4)).isoformat(), long_km, kind="long"),
            run((d + timedelta(days=5)).isoformat(), 4.0, alt_cross=True),
        ]
    if race_week:
        out += [run("2027-01-12", 3.0), run("2027-01-15", 21.1, kind="race")]
    return out


def acts(avg=16.0, longest=7.0, last7=None, prior7=None, this_week=0.0) -> dict:
    return {
        "avg_weekly_km": avg,
        "last7_km": avg if last7 is None else last7,
        "prior7_km": avg if prior7 is None else prior7,
        "longest_run_km": longest,
        "longest_run_day": "2026-12-04",
        "this_week_km": this_week,
    }


def build(judged=None, race=RACE, act=None, today=TODAY, **kw):
    return catchup.build_catchup(
        plan_weeks() if judged is None else judged, race, act or acts(), today, **kw
    )


class TestTheWeeklyRamp:
    def test_sixteen_km_grows_ten_percent_a_week(self):
        # 16 x 1.1^n: 17.6, 19.36, 21.296, 23.4256, 25.768
        out = build()
        assert out["status"] == "ok"
        build_weeks = [w for w in out["weeks"] if not w["is_race_week"]]
        assert [w["start"] for w in build_weeks] == MONDAYS
        assert [w["path_km"] for w in build_weeks] == [17.6, 19.4, 21.3, 23.4, 25.8]

    def test_the_week_is_never_asked_more_than_the_plan(self):
        # A taper week of 12 km is under the ramp (21.3), so the plan's own figure stands.
        judged = plan_weeks()
        judged = [j for j in judged if not j.planned.day.startswith("2026-12-2")]
        judged += [run("2026-12-22", 12.0)]
        week3 = next(w for w in build(judged)["weeks"] if w["start"] == "2026-12-21")
        assert week3["plan_km"] == 12.0 and week3["path_km"] == 12.0 and not week3["limited"]

    def test_race_week_is_the_plans_own(self):
        out = build()
        race_week = out["weeks"][-1]
        assert race_week["is_race_week"] and race_week["start"] == "2027-01-11"
        assert race_week["path_km"] == race_week["plan_km"] == 24.1
        assert [s["suggested_km"] for s in race_week["sessions"]] == [3.0, 21.1]
        assert race_week["sessions"][-1]["role"] == "race"

    def test_running_more_lifts_every_later_week(self):
        # The same plan from a 20 km base: 22.0, 24.2 ... against 17.6, 19.4 from 16.
        monday = date(2026, 12, 7)  # every session of the week is still to come
        steady = build(act=acts(avg=16.0), today=monday)["weeks"]
        more = build(act=acts(avg=20.0), today=monday)["weeks"]
        assert more[0]["path_km"] == 22.0 and more[1]["path_km"] == 24.2
        assert all(m["path_km"] > s["path_km"] for m, s in zip(more[:5], steady[:5]))


class TestTheLongRun:
    def test_builds_fifteen_percent_a_week_from_the_longest_recent_run(self):
        # 7.0 x 1.15^n: 8.05, 9.2575, 10.646, 12.2429, 14.0793
        longs = [w["long_path_km"] for w in build()["weeks"] if not w["is_race_week"]]
        # (8.05 shows as 8.0: it is 8.0499... in floating point)
        assert longs == [8.0, 9.3, 10.6, 12.2, 14.1]

    def test_is_never_asked_to_pass_the_plans_long_run(self):
        # The plan's long run is 7.5 this week; 8.05 is over it.
        out = build(plan_weeks(longs=[7.5, 12.9, 14.5, 16.1, 17.7]))
        assert out["weeks"][0]["long_path_km"] == 7.5
        assert out["weeks"][0]["long_plan_km"] == 7.5

    def test_a_strong_runner_gets_the_plans_long_runs(self):
        out = build(act=acts(avg=30.0, longest=14.0))
        longs = [w["long_path_km"] for w in out["weeks"] if not w["is_race_week"]]
        assert longs == [11.3, 12.9, 14.5, 16.1, 17.7]
        assert out["shortfall"]["long_run_reaches_plan"] is True

    def test_a_long_run_already_run_this_week_is_not_counted_again(self):
        # Wednesday's long run is done; the longest recent run (7.0) already holds it, so
        # next week's first step is 8.05, not 9.2575.
        judged = plan_weeks()
        for j in judged:
            if j.planned.day == "2026-12-11":
                j.planned.day, j.verdict = "2026-12-08", "done"
        out = build(judged)
        assert out["weeks"][0]["long_path_km"] is None
        assert out["weeks"][1]["long_path_km"] == 8.0  # 8.05


class TestMovingTheSessions:
    def test_scales_the_plans_own_sessions_and_invents_none(self):
        week = build()["weeks"][0]
        # Tue 8 Dec is past and not listed. Nothing is run yet this week, so 17.6 km is still to
        # come: the long run takes 8.05 and the 12 km of easy runs left share 17.6 - 8.05 =
        # 9.55: x 0.7958. The days and titles are the plan's.
        assert [(s["day"], s["plan_km"], s["suggested_km"]) for s in week["sessions"]] == [
            ("2026-12-10", 8.0, 6.4),
            ("2026-12-11", 11.3, 8.0),
            ("2026-12-12", 4.0, 3.2),
        ]
        assert sum(s["suggested_km"] for s in week["sessions"]) == pytest.approx(17.6, abs=0.2)

    def test_names_the_long_run_and_the_or_cross_day(self):
        roles = {s["title"]: s["role"] for s in build()["weeks"][0]["sessions"] if s["kind"] != "easy"}
        assert roles == {"long 11.3": "key"}
        by_day = {s["day"]: s["role"] for s in build()["weeks"][0]["sessions"]}
        assert by_day["2026-12-12"] == "skippable" and by_day["2026-12-10"] == "regular"

    def test_the_current_week_lists_only_what_is_still_to_come(self):
        judged = plan_weeks()
        judged[0].verdict = "done"  # Tue 8 Dec
        days = [s["day"] for s in build(judged)["weeks"][0]["sessions"]]
        assert "2026-12-08" not in days and "2026-12-10" in days

    def test_a_session_is_never_asked_more_than_the_plan_has_it(self):
        # A week of one 3 km easy run and a long run asks 14.3 km, under the ramp's 17.6. The
        # leftover after the long run (8.05) is 6.25 km, more than the 3 km asked: it stays 3,
        # and the week reads 8.05 + 3 = 11.05, not the ramp's figure.
        judged = [run("2026-12-10", 3.0), run("2026-12-11", 11.3, kind="long"), run("2027-01-15", 21.1, "race")]
        week = build(judged)["weeks"][0]
        assert week["sessions"][0]["suggested_km"] == 3.0
        assert week["path_km"] == 11.0 and week["long_path_km"] == 8.0


class TestShortfall:
    def test_says_what_the_ramp_can_reach_against_the_plans_peak(self):
        s = build()["shortfall"]
        # Plan weeks ask 31.3 ... 37.7; the ramp tops out at 25.8 in the week of 4 Jan.
        assert s["reaches_plan"] is False
        assert s["limited_weeks"] == 5
        assert s["reachable_peak_km"] == 25.8 and s["reachable_peak_week"] == "2027-01-04"
        assert s["plan_peak_km"] == 37.7 and s["plan_peak_week"] == "2027-01-04"
        assert s["long_run_reaches_plan"] is False and s["long_run_peak_km"] == 14.1

    def test_reaches_the_plan_when_the_runner_is_well_above_the_ramp(self):
        out = build(act=acts(avg=40.0, longest=18.0), today=date(2026, 12, 7))
        assert out["shortfall"]["reaches_plan"] is True
        build_weeks = [w for w in out["weeks"] if not w["is_race_week"]]
        assert [w["path_km"] for w in build_weeks] == [w["plan_km"] for w in build_weeks]
        assert not any(w["limited"] for w in build_weeks)


    def test_a_session_already_missed_this_week_is_not_the_ramps_doing(self):
        # Thursday: Tuesday's 8 km is gone, so only 23.3 of the week's 31.3 km can still be
        # asked, though a 40 km runner's ramp would allow all of it. It is not "limited".
        week = build(act=acts(avg=40.0, longest=18.0))["weeks"][0]
        assert week["path_km"] == 23.3 and week["plan_km"] == 31.3 and week["limited"] is False


class TestWarnings:
    def test_a_jump_over_fifteen_percent_in_actual_km_warns(self):
        out = build(act=acts(last7=23.0, prior7=20.0))  # +15.0%: exactly the line, not over it
        assert "recent_jump" not in [w["code"] for w in out["warnings"]]
        out = build(act=acts(last7=24.0, prior7=20.0))  # +20%
        jump = out["warnings"][0]
        assert (jump["code"], jump["pct"], jump["last7_km"], jump["prior7_km"]) == (
            "recent_jump", 20.0, 24.0, 20.0)
        assert out["status"] == "ok" and out["weeks"], "a warning never blocks"

    def test_base_is_the_higher_of_the_average_and_the_last_seven_days(self):
        # 28-day average 16.0, but 21.0 run in the last 7 days: the ramp starts from 21.0.
        out = build(act=acts(last7=21.0, prior7=21.0))
        assert out["progress"]["base_km"] == 21.0
        assert out["weeks"][0]["path_km"] == 20.0  # was 17.6 from the average; the plan's week caps it
        # A quieter last week does not pull the base below the 28-day average.
        out = build(act=acts(last7=8.0, prior7=16.0))
        assert out["progress"]["base_km"] == 16.0

    def test_no_prior_week_means_no_percentage_to_judge(self):
        assert build(act=acts(last7=10.0, prior7=0.0))["warnings"] == []


class TestProgress:
    def test_sits_beside_the_behind_verdict_and_the_adherence_figure(self):
        out = build(standing={"standing": "behind", "km_done_pct": 46.0}, adherence_4wk=38.0,
                    plan_peak_km=37.1, act=acts(this_week=4.2))
        p = out["progress"]
        assert (p["standing"], p["km_done_pct"], p["adherence_4wk"]) == ("behind", 46.0, 38.0)
        assert p["base_km"] == 16.0 and p["this_week_km"] == 4.2 and p["this_week_path_km"] == 17.6
        assert p["path_peak_pct_of_plan_peak"] == 69.5  # 25.8 / 37.1
        assert out["weeks"][0]["run_so_far_km"] == 4.2


class TestEdges:
    def test_no_race_ahead(self):
        out = build(race=None)
        assert out["status"] == "no_race" and out["weeks"] == [] and out["race"] is None

    def test_race_passed(self):
        assert build(today=date(2027, 1, 16))["status"] == "no_race"

    def test_no_plan(self):
        out = build(judged=[])
        assert out["status"] == "no_plan" and out["race"]["days_to_go"] == 36

    def test_a_plan_with_no_running_before_the_race_is_no_plan(self):
        assert build(judged=[run("2027-02-01", 5.0)])["status"] == "no_plan"

    def test_zero_recent_running_has_nothing_to_ramp_from(self):
        out = build(act=acts(avg=0.0, longest=0.0))
        assert out["status"] == "no_base" and out["weeks"] == []
        assert out["base"]["avg_weekly_km"] == 0.0 and out["race"]["name"] == "Doha Half"

    def test_fewer_than_four_weeks_to_go_uses_the_weeks_there_are(self):
        # Mon 28 Dec: the build weeks are 28 Dec and 4 Jan, then race week.
        out = build(today=date(2026, 12, 28), act=acts(this_week=0.0))
        assert [w["start"] for w in out["weeks"]] == ["2026-12-28", "2027-01-04", "2027-01-11"]
        assert [w["path_km"] for w in out["weeks"][:2]] == [17.6, 19.4]

    def test_race_week_alone(self):
        out = build(today=date(2027, 1, 12))
        assert [w["is_race_week"] for w in out["weeks"]] == [True]
        assert out["shortfall"] is None and out["status"] == "ok"

    def test_it_is_labelled_a_suggestion(self):
        assert "suggestion" in build()["label"] and "not coaching" in build()["label"]


@pytest.fixture
def client(settings, store, fake_ui):
    from dataclasses import replace

    return TestClient(create_app(replace(settings, ui_dir=fake_ui)))


def seed_run(store, uid: str, day: str, km: float) -> None:
    store.conn.execute(
        "INSERT INTO activities (activity_id, day, start_time_local, activity_type, "
        "distance_m, duration_s) VALUES (?, ?, ?, 'running', ?, ?)",
        (uid, day, f"{day}T05:00:00", km * 1000, km * 360),
    )
    store.conn.commit()


def seed_plan(store) -> None:
    add_calendar_race(store, day="2027-01-15")
    source_id = store.conn.execute("SELECT id FROM plan_sources").fetchone()[0]
    for i, (day, km, kind) in enumerate([
        ("2026-12-11", 11.3, "long"), ("2026-12-14", 8.0, "easy"), ("2026-12-18", 12.9, "long"),
    ]):
        store.conn.execute(
            "INSERT INTO plan_sessions (source_id, uid, recurrence_id, day, start_local, sport, kind, "
            "planned_min_m, planned_max_m, title, parse_status) "
            "VALUES (?, ?, '', ?, ?, 'running', ?, ?, ?, 'x', 'ok')",
            (source_id, f"s{i}", day, f"{day}T05:00:00", kind, km * 1000, km * 1000),
        )
    store.conn.commit()


class TestFromTheDatabase:
    def test_reads_the_actuals(self, store):
        # 28 days to 10 Dec are 13 Nov to 10 Dec. 64 km in them is 16 km a week.
        for i, (day, km) in enumerate([("2026-11-14", 7.0), ("2026-11-20", 10.0), ("2026-11-27", 17.0),
                                       ("2026-12-02", 14.0), ("2026-12-05", 8.0), ("2026-12-09", 8.0),
                                       ("2026-11-01", 30.0)]):  # the 30 km is outside the window
            seed_run(store, f"r{i}", day, km)
        a = catchup.actuals(store, TODAY)
        assert a["avg_weekly_km"] == pytest.approx(16.0)
        assert a["longest_run_km"] == 17.0 and a["longest_run_day"] == "2026-11-27"
        assert a["last7_km"] == pytest.approx(16.0)  # 4 to 10 Dec: 8 + 8
        assert a["prior7_km"] == pytest.approx(31.0)  # 27 Nov to 3 Dec: 17 + 14
        assert a["this_week_km"] == pytest.approx(8.0)  # Mon 7 to Thu 10 Dec: the 8 on the 9th

    def test_computes_a_path_from_the_plan_and_the_runs(self, store):
        seed_plan(store)
        for i, (day, km) in enumerate([("2026-11-20", 7.0), ("2026-11-27", 9.0), ("2026-12-02", 24.0),
                                       ("2026-12-05", 24.0)]):
            seed_run(store, f"r{i}", day, km)
        out = catchup.compute_catchup(store, TODAY)
        assert out["status"] == "ok" and out["race"]["days_to_go"] == 36
        assert out["base"]["avg_weekly_km"] == 16.0 and out["base"]["longest_run_km"] == 24.0

    def test_the_endpoint_and_the_assistant_tool_agree(self, client, store):
        seed_plan(store)
        seed_run(store, "r1", date.today().isoformat(), 10.0)
        body = client.get("/api/plan/catchup")
        assert body.status_code == 200
        assert {"status", "label", "weeks", "shortfall", "progress", "warnings", "base"} <= body.json().keys()
        tool = assistant_tools.call(store, "catchup_path", {})["result"]
        assert tool["status"] == body.json()["status"] and "suggestion" in tool["note"]

    def test_no_plan_is_an_answer_not_an_error(self, client):
        r = client.get("/api/plan/catchup")
        assert r.status_code == 200 and r.json()["status"] == "no_race"
