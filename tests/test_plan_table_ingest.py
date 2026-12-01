"""Following a plan from a pasted table: the preview, taking over, what the calendar keeps
judging, and handing the calendar back. The table is made up (see `test_plan_table.py`)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from odeda.analytics import plan as plan_mod
from odeda.api.server import create_app
from odeda.ingest import plan_table as PT
from odeda.plan import table as T

from tests.test_plan_table import plan_text

#: A Sunday. The next Monday is 30 Nov; the made-up 6-week plan below ends on Fri 15 Jan.
TODAY = date(2026, 11, 29)
RACE = "2027-01-15"
WEEK1 = date(2026, 12, 7)  # Monday of week 1 when the race is on Fri 15 Jan 2027, 6 weeks


def calendar(store, race: bool = True):
    """The owner's routine, every week from 2 Nov to 17 Jan: runs Mon and Tue, a ride Wed,
    gym Thu, the long run Fri, a ride Sat. And the race on 15 Jan."""
    store.conn.execute(
        "INSERT INTO plan_sources (kind, url, label, enabled) "
        "VALUES ('ics', 'https://example.test/c.ics', 'Calendar', 1)"
    )
    source = store.conn.execute("SELECT MAX(id) FROM plan_sources").fetchone()[0]
    week = [
        (0, "running", None, 6400.0, "Easy run 6.4 km"),
        # Monday holds a run and a gym session, as the owner's real calendar does: the tie that
        # once made the layout differ from one process to the next.
        (0, "strength", "gym", None, "Gym before swim"),
        (1, "running", None, 6400.0, "Run 6.4 km"),
        (2, "cycling", None, None, "Track - Biking"),
        (3, "strength", "gym", None, "Gym"),
        (4, "running", "long", 9700.0, "Long Run"),
        (5, "cycling", None, None, "Ride"),
    ]
    monday = date(2026, 11, 2)
    n = 0
    while monday <= date(2027, 1, 18):
        for wd, sport, kind, m, title in week:
            day = (monday + timedelta(days=wd)).isoformat()
            if race and day == RACE:
                continue
            store.conn.execute(
                "INSERT INTO plan_sessions (source_id, uid, recurrence_id, day, sport, kind, "
                "planned_min_m, planned_max_m, title, parse_status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'ok')",
                (source, f"cal{n}", day, day, sport, kind, m, m, title),
            )
            n += 1
        monday += timedelta(weeks=1)
    if race:
        store.conn.execute(
            "INSERT INTO plan_sessions (source_id, uid, recurrence_id, day, start_local, sport, "
            "kind, planned_min_m, planned_max_m, title, parse_status) VALUES "
            "(?, 'race', ?, ?, ?, 'running', 'race', 21097.5, 21097.5, "
            "'RACE: Doha Half Marathon', 'ok')",
            (source, RACE, RACE, f"{RACE}T07:35:00"),
        )
    store.conn.commit()


def activity(store, aid, day, kind, metres, seconds):
    store.conn.execute(
        "INSERT INTO activities (activity_id, day, start_time_local, activity_type, "
        "distance_m, duration_s, moving_time_s) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (aid, day, f"{day}T06:00:00", kind, metres, seconds, seconds),
    )
    store.conn.commit()


def follow(store, text=None, **over):
    kw = dict(name="Made-up plan", race_date=RACE, today=TODAY)
    return PT.apply(store, text or plan_text(6), **{**kw, **over})


def judged(store, today):
    judged_, _ = plan_mod.judge_all(store, today)
    return {(j.planned.day, j.planned.sport): j for j in judged_}


class TestPreview:
    def test_it_writes_nothing(self, store):
        calendar(store)
        before = store.scalar("SELECT COUNT(*) FROM plan_sessions")
        PT.preview(store, plan_text(6), name="x", race_date=RACE, today=TODAY)
        assert store.scalar("SELECT COUNT(*) FROM plan_sessions") == before
        assert store.scalar("SELECT COUNT(*) FROM plans") == 0

    def test_takeover_defaults_to_the_next_monday(self, store):
        calendar(store)
        out = PT.preview(store, plan_text(6), race_date=RACE, today=TODAY)
        assert out["effective_day"] == "2026-11-30"
        # From a Monday it is the Monday a week on, never today.
        assert PT.next_monday(date(2026, 11, 30)) == date(2026, 12, 7)

    def test_the_race_defaults_to_the_calendars(self, store):
        calendar(store)
        out = PT.preview(store, plan_text(6), today=TODAY)
        assert out["goal"]["date"] == RACE and out["week1_monday"] == WEEK1.isoformat()

    def test_it_fits_the_plan_to_the_owners_week(self, store):
        calendar(store)
        out = PT.preview(store, plan_text(6), race_date=RACE, today=TODAY)
        by_plan = {r["plan_day"]: r["my_day"] for r in out["layout"]}
        # Long Sun -> Fri; runs Tue, Thu -> Mon, Tue; run-or-cross Wed -> Wed; cross Sat -> Sat.
        assert by_plan == {"Tue": "Mon", "Wed": "Wed", "Thu": "Tue", "Sat": "Sat", "Sun": "Fri"}
        assert all(r["note"] is None for r in out["layout"])

    def test_it_says_what_the_calendar_stops_being_judged_for(self, store):
        calendar(store)
        out = PT.preview(store, plan_text(6), race_date=RACE, today=TODAY)
        assert out["sports"] == ["cross", "running"] and out["calendar_set_aside"] > 0

    def test_a_calendar_race_on_another_day_is_warned_about(self, store):
        calendar(store)
        out = PT.preview(store, plan_text(6), race_date="2027-01-16", today=TODAY)
        assert any("your calendar's race is on 2027-01-15" in w for w in out["warnings"])

    def test_text_that_is_not_a_plan_is_an_error(self, store):
        with pytest.raises(T.PlanTableError):
            PT.preview(store, "hello", race_date=RACE, today=TODAY)

    def test_a_bad_date_is_an_error(self, store):
        with pytest.raises(T.PlanTableError, match="race date"):
            PT.preview(store, plan_text(6), race_date="soon", today=TODAY)


class TestApply:
    def test_the_sessions_are_written_as_plan_rows(self, store):
        calendar(store)
        out = follow(store)
        assert out["plan_id"] and out["sessions"] == store.scalar(
            "SELECT COUNT(*) FROM plan_sessions WHERE plan_id = ?", (out["plan_id"],)
        )
        row = store.query(
            "SELECT * FROM plan_sessions WHERE plan_id = ? AND day = '2026-12-09'",
            (out["plan_id"],),
        )[0]
        # Week 1's Wednesday: "3 km run or cross", on the owner's Wednesday.
        assert (row["sport"], row["planned_min_m"], row["alt_cross"], row["parse_status"]) == (
            "running", 3000.0, 1, "ok")
        assert row["source_id"] is None and row["parse_source"] == "plan"

    def test_the_long_columns_runs_are_long_runs(self, store):
        calendar(store)
        out = follow(store)
        kinds = {
            r["day"]: r["kind"]
            for r in store.query("SELECT day, kind FROM plan_sessions WHERE plan_id = ?",
                                 (out["plan_id"],))
        }
        assert kinds["2026-12-11"] == "long" and kinds[RACE] == "race"

    def test_the_calendar_is_not_touched(self, store):
        calendar(store)
        before = store.scalar("SELECT COUNT(*) FROM plan_sessions WHERE plan_id IS NULL")
        follow(store)
        assert store.scalar(
            "SELECT COUNT(*) FROM plan_sessions WHERE plan_id IS NULL AND withdrawn_at IS NULL"
        ) == before

    def test_earlier_weeks_are_left_alone(self, store):
        calendar(store)
        out = follow(store, effective_day="2026-12-14")  # the Monday of week 2
        assert out["skipped_before"] == 5
        first = store.scalar("SELECT MIN(day) FROM plan_sessions WHERE plan_id IS NOT NULL")
        assert first >= "2026-12-14"

    def test_a_ragged_plan_is_refused(self, store):
        calendar(store)
        with pytest.raises(PT.PlanTableApplyError, match="too many"):
            follow(store, plan_text(6).replace("km run", "see notes"))
        assert store.scalar("SELECT COUNT(*) FROM plans") == 0

    def test_a_second_plan_stops_the_first_where_it_takes_over(self, store):
        calendar(store)
        first = follow(store)["plan_id"]
        second = follow(store, name="Second", effective_day="2026-12-21")["plan_id"]
        row = store.query("SELECT status, end_day FROM plans WHERE id = ?", (first,))[0]
        assert row["status"] == "stopped" and row["end_day"] == "2026-12-20"
        later = store.scalar(
            "SELECT COUNT(*) FROM plan_sessions WHERE plan_id = ? AND withdrawn_at IS NULL "
            "AND day >= '2026-12-21'", (first,))
        assert later == 0
        assert [p["id"] for p in plan_mod.active_plans(store)] == [second]


class TestPrecedence:
    """The plan is the main focus; the calendar still judges what the plan does not cover."""

    def test_the_plans_runs_replace_the_calendars_in_its_window(self, store):
        calendar(store)
        follow(store)
        week = {k: v for k, v in judged(store, date(2026, 12, 7)).items() if "2026-12-07" <= k[0] <= "2026-12-13"}
        runs = sorted(d for d, sport in week if sport == "running")
        # Mon, Tue, Wed (run-or-cross) and the long run Fri: the plan's, not the calendar's 6.4s.
        assert runs == ["2026-12-07", "2026-12-08", "2026-12-09", "2026-12-11"]
        assert week[("2026-12-07", "running")].planned.min_m == 4500.0
        assert week[("2026-12-11", "running")].planned.kind == "long"

    def test_the_calendars_gym_is_still_judged(self, store):
        calendar(store)
        follow(store)
        week = judged(store, date(2026, 12, 7))
        assert ("2026-12-10", "strength") in week

    def test_the_calendars_ride_on_a_cross_day_is_the_cross_session(self, store):
        calendar(store)
        follow(store)
        week = judged(store, date(2026, 12, 7))
        assert ("2026-12-12", "cycling") not in week and ("2026-12-12", "cross") in week
        assert ("2026-12-09", "cycling") not in week  # Wednesday's ride, the run-or-cross day

    def test_the_calendar_is_back_after_the_plans_last_day(self, store):
        calendar(store, race=False)
        follow(store)
        week = judged(store, date(2027, 1, 20))
        # The Monday after the race: the calendar's own run, 6.4 km, is judged again.
        assert week[("2027-01-18", "running")].planned.min_m == 6400.0
        # And the plan's last day itself is still the plan's.
        assert week[("2027-01-15", "running")].planned.kind == "race"
        before = judged(store, date(2026, 11, 29))
        assert before[("2026-11-24", "running")].planned.min_m == 6400.0  # earlier weeks keep the calendar

    def test_a_calendar_ride_off_a_cross_day_is_still_judged(self, store):
        calendar(store)
        store.conn.execute(
            "INSERT INTO plan_sessions (source_id, uid, recurrence_id, day, sport, title, "
            "planned_min_m, parse_status) VALUES (1, 'extra', '2026-12-10', '2026-12-10', "
            "'cycling', 'Extra ride', NULL, 'ok')")
        store.conn.commit()
        follow(store)
        assert ("2026-12-10", "cycling") in judged(store, date(2026, 12, 7))

    def test_stopping_hands_the_calendar_back(self, store):
        calendar(store)
        plan_id = follow(store)["plan_id"]
        PT.stop(store, plan_id, today=date(2026, 12, 14))
        week = judged(store, date(2026, 12, 21))
        # From the stop day on, the calendar's runs are judged again, and no plan sessions.
        assert ("2026-12-15", "running") in week and week[("2026-12-15", "running")].planned.min_m == 6400.0
        assert ("2026-12-15", "cross") not in week
        assert plan_mod.active_plans(store) == []


class TestJudging:
    def test_run_or_cross_is_done_by_a_ride(self, store):
        calendar(store)
        follow(store)
        activity(store, "ride1", "2026-12-09", "cycling", 20000.0, 3000)
        v = judged(store, date(2026, 12, 14))[("2026-12-09", "running")]
        assert v.verdict == "done" and v.actual_sport == "cycling"

    def test_a_run_does_the_run_or_cross_too(self, store):
        calendar(store)
        follow(store)
        activity(store, "run1", "2026-12-09", "running", 3100.0, 1200)
        assert judged(store, date(2026, 12, 14))[("2026-12-09", "running")].verdict == "done"

    def test_a_cross_session_is_judged_on_time(self, store):
        calendar(store)
        follow(store)  # week 1's Saturday: 35 min cross
        activity(store, "ride2", "2026-12-12", "cycling", 9000.0, 1200)  # 20 min
        assert judged(store, date(2026, 12, 14))[("2026-12-12", "cross")].verdict == "short"
        activity(store, "swim2", "2026-12-19", "swimming", 1500.0, 2700)  # week 2: 40 min
        assert judged(store, date(2026, 12, 21))[("2026-12-19", "cross")].verdict == "done"

    def test_a_run_is_not_cross_training(self, store):
        calendar(store)
        follow(store)
        activity(store, "run3", "2026-12-12", "running", 5000.0, 2400)
        assert judged(store, date(2026, 12, 14))[("2026-12-12", "cross")].verdict == "missed"

    def test_a_short_run_and_a_missed_run_are_judged_as_ever(self, store):
        calendar(store)
        follow(store)
        activity(store, "run4", "2026-12-07", "running", 3000.0, 1100)  # 3 of 4.5 km
        week = judged(store, date(2026, 12, 14))
        assert week[("2026-12-07", "running")].verdict == "short"
        assert week[("2026-12-08", "running")].verdict == "missed"

    def test_a_tune_up_race_not_run_is_not_a_miss(self, store):
        calendar(store)
        text = plan_text(6).replace("7.5 km run", "5-K Race", 1)  # week 1's long day
        follow(store, text)
        j = judged(store, date(2026, 12, 14))[("2026-12-11", "running")]
        assert j.planned.kind == "race" and j.planned.optional and not j.counts


class TestWeeklyKilometres:
    def week(self, store, today):
        weeks = plan_mod.weekly(plan_mod.judge_all(store, today)[0])
        return next(w for w in weeks if w["week"] == "2026-W50")  # 7-13 Dec

    def test_run_or_cross_done_as_a_ride_is_not_run_kilometres_owed(self, store):
        calendar(store)
        follow(store)
        # Week 1 asks runs of 4.5 + 4.5 + 3 (or cross) + long 7.5 = 19.5 km on foot.
        assert self.week(store, date(2026, 12, 14))["planned_km"] == 19.5
        activity(store, "ride", "2026-12-09", "cycling", 20000.0, 3000)
        assert self.week(store, date(2026, 12, 14))["planned_km"] == 16.5

    def test_an_optional_tune_up_is_not_kilometres_the_week_asks_for(self, store):
        calendar(store)
        text = plan_text(6).replace("7.5 km run", "5-K Race", 1)  # week 1's long day
        follow(store, text)
        # Week 1 asks 4.5 + 4.5 + 3 = 12 km; the optional 5K is on offer, not owed.
        assert self.week(store, date(2026, 12, 14))["planned_km"] == 12.0

    def test_done_on_foot_it_still_counts(self, store):
        calendar(store)
        follow(store)
        activity(store, "run", "2026-12-09", "running", 3100.0, 1200)
        assert self.week(store, date(2026, 12, 14))["planned_km"] == 19.5


class TestGoalAndName:
    def test_the_calendars_race_is_the_goal_when_the_plan_agrees(self, store):
        calendar(store)
        follow(store)
        race = plan_mod.goal_race(store, TODAY)
        assert race["date"] == RACE and race["start_local"] == "07:35"  # the calendar's entry

    def test_the_plan_names_the_goal_when_the_calendar_has_none(self, store):
        calendar(store, race=False)
        follow(store)
        race = plan_mod.goal_race(store, TODAY)
        assert (race["name"], race["date"], race["distance_m"]) == ("Half Marathon", RACE, 21097.5)

    def test_a_tune_up_is_never_the_goal(self, store):
        calendar(store, race=False)
        text = plan_text(6).replace("7.5 km run", "5-K Race", 1)
        follow(store, text)
        assert plan_mod.goal_race(store, TODAY)["date"] == RACE  # not the 5K on 11 Dec

    def test_without_a_plan_the_calendar_decides_as_before(self, store):
        calendar(store)
        race = plan_mod.goal_race(store, TODAY)
        assert race["name"] == "Doha Half Marathon" and race["date"] == RACE

    def test_today_names_the_plan_and_its_week(self, store):
        calendar(store)
        follow(store)
        named = plan_mod.active_plan(store, date(2026, 12, 15), None)
        assert named == {"kind": "named", "name": "Made-up plan", "week": 2, "weeks": 6}

    def test_an_unreviewed_review_race_is_not_a_skipped_tune_up(self, store):
        calendar(store, race=False)
        text = plan_text(6).replace("7.5 km run", "5-K Race", 1)
        follow(store, text)
        assert plan_mod.past_race(store, date(2026, 12, 20)) is None


class TestCurrent:
    def test_none_without_a_plan(self, store):
        assert PT.current(store) == []

    def test_where_the_plan_stands(self, store):
        calendar(store)
        follow(store)
        cur = PT.current(store, date(2026, 12, 15))[0]
        assert cur["week"] == 2 and cur["weeks"] == 6 and cur["goal_day"] == RACE
        assert cur["layout"]["Sun"] == "Fri" and cur["sports"] == ["cross", "running"]


class TestEndpoints:
    @pytest.fixture
    def client(self, settings, store, fake_ui):
        calendar(store)
        return TestClient(create_app(replace(settings, ui_dir=fake_ui)))

    BODY = {"text": plan_text(6), "name": "Made-up plan", "race_date": RACE,
            "effective_day": "2026-11-30"}

    def test_preview_then_apply_then_current_then_stop(self, client):
        prev = client.post("/api/plan/table/preview", json=self.BODY)
        assert prev.status_code == 200 and prev.json()["status"] == "preview"
        assert client.get("/api/plan/table").json() == []
        done = client.post("/api/plan/table", json=self.BODY)
        assert done.status_code == 200 and done.json()["plan_id"]
        cur = client.get("/api/plan/table").json()[0]
        assert cur["name"] == "Made-up plan" and cur["goal_day"] == RACE
        stopped = client.delete(f"/api/plan/table/{cur['id']}")
        assert stopped.json()["status"] == "stopped"
        assert client.get("/api/plan/table").json() == []

    def test_the_plan_page_names_it_once_it_has_taken_over(self, client):
        # Taken over from today, so it is already on; before its day it is still the calendar.
        client.post("/api/plan/table", json={**self.BODY, "effective_day": date.today().isoformat()})
        plan = client.get("/api/plan").json()
        assert plan["active_plan"]["name"] == "Made-up plan"
        assert plan["active_plan"]["week"] >= 1

    def test_a_bad_table_is_a_422(self, client):
        assert client.post("/api/plan/table/preview", json={**self.BODY, "text": "hi"}).status_code == 422

    def test_stopping_an_unknown_plan_is_a_404(self, client):
        assert client.delete("/api/plan/table/999").status_code == 404

    def test_the_demo_may_preview_but_not_follow(self, settings, store, fake_ui):
        calendar(store)
        demo = TestClient(create_app(replace(settings, ui_dir=fake_ui, demo=True)))
        assert demo.post("/api/plan/table/preview", json=self.BODY).status_code == 200
        assert demo.post("/api/plan/table", json=self.BODY).status_code == 403
        assert demo.delete("/api/plan/table/1").status_code == 403


ROWS = (
    "week,day,session\n"
    "1,Tue,Run 5 km\n"
    "1,Thu,Swim 1500 m\n"
    "1,Thu,Run 30 min\n"
    "1,Sat,Bike 60 min then run 20 min\n"
    "2,Tue,Run 6 km\n"
)


class TestRowsAndBricks:
    def test_a_swim_in_metres_and_a_brick_are_written_and_judged(self, store):
        PT.apply(store, ROWS, name="Rows", week1_monday="2026-12-07", today=TODAY, layout={})
        rows = store.query(
            "SELECT uid, day, sport, planned_min_m, planned_duration_s FROM plan_sessions "
            "WHERE plan_id IS NOT NULL ORDER BY day, uid"
        )
        uids = [r["uid"] for r in rows]
        assert len(uids) == len(set(uids)) == 6
        assert {(r["day"], r["sport"]) for r in rows} >= {
            ("2026-12-10", "swimming"), ("2026-12-10", "running"),
            ("2026-12-12", "cycling"), ("2026-12-12", "running"),
        }
        activity(store, "s1", "2026-12-10", "lap_swimming", 1400.0, 2100)  # 1400 of 1500 m
        activity(store, "r1", "2026-12-10", "running", 5000.0, 1800)
        activity(store, "b1", "2026-12-12", "cycling", 25000.0, 3600)
        week = judged(store, date(2026, 12, 14))
        assert week[("2026-12-10", "swimming")].verdict == "short"
        assert week[("2026-12-10", "running")].verdict == "done"
        assert week[("2026-12-12", "cycling")].verdict == "done"
        assert week[("2026-12-12", "running")].verdict == "missed"  # the run off the bike

    def test_the_preview_shows_swim_metres_in_the_week(self, store):
        out = PT.preview(store, ROWS, name="Rows", week1_monday="2026-12-07", today=TODAY, layout={})
        assert out["weekly"][0]["swim_m"] == 1500
        assert "swimming" in out["sports"]

    def test_a_dated_file_keeps_its_days_without_a_race_date(self, store):
        dated = "date,title\n2026-12-08,Run 5 km\n2026-12-15,Run 6 km\n"
        out = PT.apply(store, dated, name="Dated", today=TODAY)
        assert out["first_day"] == "2026-12-08" and out["last_day"] == "2026-12-15"

    def test_a_ride_plan_sets_aside_the_calendars_rides(self, store):
        calendar(store)
        PT.apply(store, "week,day,session\n1,Sat,Bike 90 min\n", name="Ride", week1_monday="2026-12-07",
                 today=TODAY, layout={})
        activity(store, "ride5", "2026-12-12", "cycling", 30000.0, 5400)
        assert judged(store, date(2026, 12, 14))[("2026-12-12", "cycling")].verdict == "done"


class TestSeveralPlans:
    STRENGTH = "week,day,session\n1,Mon,Strength\n1,Thu,Strength\n2,Mon,Strength\n"

    def test_a_plan_for_another_sport_runs_beside_the_first(self, store):
        calendar(store)
        run = follow(store)["plan_id"]
        out = PT.apply(store, self.STRENGTH, name="Lifting", week1_monday="2026-12-07",
                       today=TODAY, layout={})
        assert out["replaces"] == [] and out["alongside"] == ["Made-up plan"]
        assert [p["id"] for p in plan_mod.active_plans(store)] == [run, out["plan_id"]]
        assert [p["name"] for p in PT.current(store, date(2026, 12, 8))] == ["Made-up plan", "Lifting"]

    def test_a_plan_for_the_same_sport_still_replaces_it(self, store):
        calendar(store)
        follow(store)
        out = PT.preview(store, plan_text(6), name="Again", race_date=RACE, today=TODAY)
        assert out["replaces"] == ["Made-up plan"] and out["alongside"] == []

    def test_each_plan_is_judged_on_its_own_sport(self, store):
        calendar(store)
        follow(store)
        PT.apply(store, self.STRENGTH, name="Lifting", week1_monday="2026-12-07",
                 today=TODAY, layout={"0": 0, "3": 3})
        activity(store, "lift1", "2026-12-07", "strength_training", None, 3000)
        activity(store, "run9", "2026-12-08", "running", 4500.0, 1700)
        week = judged(store, date(2026, 12, 14))
        assert week[("2026-12-07", "strength")].verdict == "done"
        assert week[("2026-12-08", "running")].verdict == "done"
        # The plan the owner lifts by replaces the calendar's gym in its window.
        assert week[("2026-12-10", "strength")].verdict == "missed"

    def test_stopping_one_leaves_the_other(self, store):
        calendar(store)
        run = follow(store)["plan_id"]
        PT.apply(store, self.STRENGTH, name="Lifting", week1_monday="2026-12-07",
                 today=TODAY, layout={})
        PT.stop(store, run, today=date(2026, 12, 9))
        assert [p["name"] for p in plan_mod.active_plans(store)] == ["Lifting"]

    def test_today_names_both(self, store):
        calendar(store)
        follow(store)
        PT.apply(store, self.STRENGTH, name="Lifting", week1_monday="2026-12-07",
                 today=TODAY, layout={})
        assert plan_mod.followed_plan(store, date(2026, 12, 9))["name"] == "Made-up plan + Lifting"

