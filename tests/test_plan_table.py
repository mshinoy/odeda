"""A plan from a pasted table: reading it, fitting it to the owner's week, and saying what
could not be read. The tables here are made up, in the shape of a published plan's (weeks
down the side, Monday to Sunday across), never copied from one."""

from __future__ import annotations

from datetime import date

import pytest

from odeda.plan import table as T

HEADER = "Week\tMon\tTue\tWed\tThu\tFri\tSat\tSun"


def _week(n, *cells):
    return f"{n}\t" + "\t".join(cells)


def plan_text(weeks: int = 6, race_cell: str = "Half Marathon") -> str:
    """Made up: runs on Tue and Thu, a run-or-cross Wednesday, a cross Saturday, and a long
    run on Sunday that grows by 1.5 km a week; the last Sunday is the race."""
    rows = [HEADER]
    for w in range(1, weeks + 1):
        easy = 4.0 + 0.5 * w
        long_ = 6.0 + 1.5 * w
        sunday = race_cell if w == weeks else f"{long_:g} km run"
        rows.append(_week(
            w, "Rest", f"{easy:g} km run", "3 km run or cross", f"{easy:g} km run", "Rest",
            f"{30 + 5 * w} min cross", sunday,
        ))
    return "\n".join(rows)


#: The owner's usual week: runs Mon and Tue, a ride Wed, gym Thu, the long run Fri, a ride Sat.
OWNER = {0: "run", 1: "run", 2: "cross", 3: "gym", 4: "long", 5: "cross"}


class TestCell:
    @pytest.mark.parametrize("text", ["Rest", "rest", "Off", "", "-", "—"])
    def test_rest_is_no_session(self, text):
        assert T.parse_cell(text) is None

    def test_a_run_with_a_unit(self):
        c = T.parse_cell("4.8 km run")
        assert (c.sport, c.min_m, c.alt_cross, c.optional) == ("running", 4800.0, False, False)

    def test_miles_are_converted_exactly(self):
        assert T.parse_cell("3 mi run").min_m == pytest.approx(3 * 1609.344)
        assert T.parse_cell("3 miles run").min_m == pytest.approx(4828.032)

    def test_a_bare_number_is_not_read(self):
        # A guess would put a wrong number in every week.
        assert isinstance(T.parse_cell("5 run"), str)

    def test_run_or_cross_keeps_the_alternative(self):
        c = T.parse_cell("3.2 km run or cross")
        assert c.sport == "running" and c.min_m == 3200.0 and c.alt_cross is True

    def test_cross_is_a_sport_with_a_time(self):
        c = T.parse_cell("30 min cross")
        assert (c.sport, c.duration_s, c.min_m) == ("cross", 1800.0, None)

    def test_an_hour_and_minutes(self):
        assert T.parse_cell("1 h 30 min cross").duration_s == 5400.0

    def test_rest_or_easy_run_is_an_optional_run(self):
        c = T.parse_cell("Rest or easy run")
        assert (c.sport, c.kind, c.optional, c.min_m) == ("running", "easy", True, None)

    @pytest.mark.parametrize(
        "text, metres",
        [("5-K Race", 5000.0), ("10-K Race", 10000.0), ("Half Marathon", 21097.5),
         ("Marathon", 42195.0), ("10 km race", 10000.0), ("5 mi race", 5 * 1609.344)],
    )
    def test_races_carry_their_distance(self, text, metres):
        c = T.parse_cell(text)
        assert c.kind == "race" and c.min_m == pytest.approx(metres)

    def test_a_race_with_no_distance_is_still_a_race(self):
        c = T.parse_cell("Race day")
        assert c.kind == "race" and c.min_m is None

    @pytest.mark.parametrize("text", ["Taper", "see notes", "30 min", "4.8 km", "400 km run"])
    def test_what_cannot_be_read_says_why(self, text):
        assert isinstance(T.parse_cell(text), str)

    def test_a_very_long_cell_is_not_one_session(self):
        assert "too long" in T.parse_cell("x" * 500)

    def test_an_impossible_duration_is_refused(self):
        assert isinstance(T.parse_cell("12 h cross"), str)


class TestGrid:
    def test_reads_weeks_and_cells(self):
        g = T.read_grid(plan_text(4))
        assert g.weeks == 4 and g.unreadable == []
        assert g.cells[(1, 1)].min_m == 4500.0
        assert (1, 0) not in g.cells  # a rest day stores nothing

    def test_stops_at_the_first_line_that_is_not_the_next_week(self):
        """A pasted web page carries its menu and links after the table."""
        text = plan_text(3) + "\nHalf Marathon Training\n[Novice 1](https://x)\nPrograms\n4\tRest\t1 km run"
        assert T.read_grid(text).weeks == 3

    def test_a_header_is_optional(self):
        text = "\n".join(plan_text(3).splitlines()[1:])
        assert T.read_grid(text).weeks == 3

    def test_unreadable_cells_are_listed_not_guessed(self):
        text = plan_text(3).replace("3 km run or cross", "see notes", 1)
        g = T.read_grid(text)
        assert [(u.week, u.weekday, u.text) for u in g.unreadable] == [(1, 2, "see notes")]

    def test_a_short_week_is_an_error(self):
        with pytest.raises(T.PlanTableError, match="week 2 has 3 days"):
            T.read_grid(HEADER + "\n" + _week(1, *["Rest"] * 7) + "\n2\tRest\tRest\tRest")

    @pytest.mark.parametrize("text", ["", "   \n  ", "nothing here\nat all"])
    def test_text_that_is_not_a_plan_is_an_error(self, text):
        with pytest.raises(T.PlanTableError):
            T.read_grid(text)

    def test_a_csv_works_too(self):
        text = "Week,Mon,Tue,Wed,Thu,Fri,Sat,Sun\n1,Rest,4 km run,Rest,4 km run,Rest,Rest,8 km run"
        assert T.read_grid(text).cells[(1, 6)].min_m == 8000.0


class TestRoles:
    def test_the_long_column_is_the_one_that_holds_the_longest_run(self):
        roles = T.column_roles(T.read_grid(plan_text()))
        assert roles == {1: "run", 2: "run-or-cross", 3: "run", 5: "cross", 6: "long"}

    def test_a_race_does_not_stop_its_column_being_the_long_one(self):
        # The last Sunday is the race; Sunday is still the long run's column.
        assert T.column_roles(T.read_grid(plan_text(3)))[6] == "long"


class TestOptionalColumn:
    def text(self):
        """Every week's Friday is "Rest or easy run": nothing is ever owed on that column."""
        out = []
        for i, line in enumerate(plan_text(6).splitlines()):
            cells = line.split("\t")
            if i > 0:
                cells[5] = "Rest or easy run"  # Week, Mon, Tue, Wed, Thu, Fri, ...
            out.append("\t".join(cells))
        return "\n".join(out)

    def test_a_column_of_optional_runs_has_its_own_role(self):
        roles = T.column_roles(T.read_grid(self.text()))
        assert roles[4] == "optional-run" and roles[6] == "long"

    def test_it_is_placed_last_and_says_so_in_words(self):
        roles = T.column_roles(T.read_grid(self.text()))
        layout, notes = T.fit_layout(roles, OWNER)
        assert layout[6] == 4  # the long run still gets the long-run day
        assert 4 in notes and "optional run" in notes[4]
        assert len(set(layout.values())) == len(layout)


class TestFit:
    def roles(self):
        return T.column_roles(T.read_grid(plan_text()))

    def test_the_owners_week_is_matched_role_for_role(self):
        layout, notes = T.fit_layout(self.roles(), OWNER)
        assert notes == {}
        # Long run Sun -> Fri; the two runs (Tue, Thu) -> Mon, Tue; run-or-cross Wed -> the
        # ride on Wed; cross Sat -> the ride on Sat.
        assert layout == {6: 4, 1: 0, 3: 1, 2: 2, 5: 5}

    def test_what_cannot_be_matched_goes_to_the_nearest_free_day_and_says_so(self):
        owner = {0: "run", 4: "long"}  # one run day only: the second run has nowhere to go
        layout, notes = T.fit_layout(self.roles(), owner)
        assert layout[6] == 4 and layout[1] == 0
        assert 3 in notes and "Thu" in notes[3]
        assert len(set(layout.values())) == len(layout)  # no two sessions on one day

    def test_it_avoids_the_owners_gym_day_when_it_can(self):
        owner = {0: "run", 3: "gym", 4: "long"}
        layout, _ = T.fit_layout(self.roles(), owner)
        assert 3 not in [layout[c] for c in (2, 3, 5)]

    def test_no_baseline_keeps_the_plans_own_days_as_near_as_it_can(self):
        layout, notes = T.fit_layout(self.roles(), {})
        assert layout[1] == 1 and layout[6] == 6 and set(notes) == set(self.roles())

    def test_baseline_from_the_calendar_pattern(self):
        rows = [
            {"day": "2026-11-23", "sport": "running", "kind": None, "planned_min_m": 6400},
            {"day": "2026-11-24", "sport": "running", "kind": None, "planned_min_m": 6400},
            {"day": "2026-11-25", "sport": "cycling", "kind": None, "planned_min_m": None},
            {"day": "2026-11-26", "sport": "strength", "kind": "gym", "planned_min_m": None},
            {"day": "2026-11-27", "sport": "running", "kind": "long", "planned_min_m": 9700},
            {"day": "2026-11-28", "sport": "cycling", "kind": None, "planned_min_m": None},
            {"day": "2026-11-29", "sport": "rest", "kind": "rest", "planned_min_m": None},
        ]
        assert T.baseline_roles(rows) == OWNER

    def calendar_week(self, weeks=4):
        """The owner's real pattern: Monday holds a run AND a gym session."""
        rows = []
        for w in range(weeks):
            monday = date(2026, 11, 2).toordinal() + 7 * w
            d = lambda off: date.fromordinal(monday + off).isoformat()  # noqa: E731
            rows += [
                {"day": d(0), "sport": "running", "kind": "easy", "planned_min_m": 6400},
                {"day": d(0), "sport": "strength", "kind": None, "planned_min_m": None},
                {"day": d(1), "sport": "running", "kind": None, "planned_min_m": 6400},
                {"day": d(2), "sport": "cycling", "kind": None, "planned_min_m": None},
                {"day": d(3), "sport": "strength", "kind": None, "planned_min_m": None},
                {"day": d(4), "sport": "running", "kind": "long", "planned_min_m": 9700},
                {"day": d(5), "sport": "cycling", "kind": None, "planned_min_m": None},
            ]
        return rows

    def test_a_day_with_a_run_and_a_gym_session_is_a_run_day(self):
        roles = T.baseline_roles(self.calendar_week())
        assert roles[0] == "run" and roles[3] == "gym"

    def test_it_never_depends_on_the_order_of_the_rows(self):
        """The first version picked a weekday's sport from a set, so a tie (a run and a gym
        session on the same Monday) came out differently from one process to the next and
        the plan was laid out differently on dev and on prod."""
        import random

        rows = self.calendar_week()
        want = T.baseline_roles(rows)
        for seed in range(20):
            shuffled = rows[:]
            random.Random(seed).shuffle(shuffled)
            assert T.baseline_roles(shuffled) == want

    def test_the_result_is_the_same_under_every_hash_seed(self):
        import subprocess, sys, textwrap

        code = textwrap.dedent(
            """
            import sys; sys.path.insert(0, ".")
            from tests.test_plan_table import TestFit
            from odeda.plan import table as T
            print(sorted(T.baseline_roles(TestFit().calendar_week()).items()))
            """
        )
        seen = {
            subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           env={"PYTHONHASHSEED": str(seed), "PATH": ""}, check=True).stdout
            for seed in range(6)
        }
        assert len(seen) == 1

    def test_a_one_off_does_not_change_the_routine(self):
        rows = self.calendar_week(6) + [
            {"day": "2026-11-13", "sport": "cycling", "kind": "cross", "planned_min_m": 40000},
        ]
        assert T.baseline_roles(rows)[4] == "long"  # not turned into a ride day by one 40 km ride

    def test_gym_days_are_found_even_when_a_run_is_on_them_too(self):
        assert T.baseline_gym_days(self.calendar_week()) == {0, 3}

    def test_a_day_with_a_run_and_a_gym_session_still_takes_a_run(self):
        roles = T.column_roles(T.read_grid(plan_text()))
        baseline = T.baseline_roles(self.calendar_week())
        layout, notes = T.fit_layout(roles, baseline, T.baseline_gym_days(self.calendar_week()))
        # Long Sun -> Fri; runs Tue, Thu -> Mon, Tue; run-or-cross Wed -> Wed; cross Sat -> Sat.
        assert layout == {6: 4, 1: 0, 3: 1, 2: 2, 5: 5} and notes == {}

    def test_the_longest_run_day_is_the_long_one_when_the_calendar_does_not_say(self):
        rows = [
            {"day": "2026-11-23", "sport": "running", "kind": None, "planned_min_m": 5000},
            {"day": "2026-11-27", "sport": "running", "kind": None, "planned_min_m": 12000},
        ]
        assert T.baseline_roles(rows) == {0: "run", 4: "long"}


class TestBuild:
    KW = dict(name="Test plan", effective_day=date(2026, 11, 30))

    def build(self, **over):
        kw = {**self.KW, "race_date": date(2027, 1, 15), "baseline": OWNER, **over}
        return T.build(plan_text(), **kw)

    def test_the_race_lands_on_its_date_and_the_weeks_count_back_from_it(self):
        b = self.build(effective_day=date(2026, 1, 1))
        # Race Fri 15 Jan 2027; week 6 is the week of Mon 11 Jan; week 1 starts 5 weeks before.
        assert b.week1_monday == "2026-12-07"
        race = [s for s in b.sessions if s.cell.kind == "race"]
        assert [s.day for s in race] == ["2027-01-15"] and race[0].placed == "mapped"
        assert b.goal == {"name": "Half Marathon", "date": "2027-01-15", "distance_m": 21097.5}

    def test_a_race_date_on_a_different_weekday_moves_the_race_and_says_so(self):
        b = self.build(effective_day=date(2026, 1, 1), race_date=date(2027, 1, 16))  # a Saturday
        race = next(s for s in b.sessions if s.cell.kind == "race")
        assert race.day == "2027-01-16" and race.placed == "race-date"
        assert any("moved to your race date" in w for w in b.warnings)

    def test_days_follow_the_layout(self):
        b = self.build(effective_day=date(2026, 1, 1))
        week1 = {s.plan_weekday: date.fromisoformat(s.day).weekday() for s in b.sessions if s.week == 1}
        assert week1 == {1: 0, 2: 2, 3: 1, 5: 5, 6: 4}

    def test_sessions_before_the_takeover_day_are_left_out_and_counted(self):
        b = self.build(effective_day=date(2026, 12, 14))  # the Monday of week 2
        assert min(s.day for s in b.sessions) >= "2026-12-14"
        assert b.skipped_before == 5  # week 1's five sessions

    def test_nothing_after_the_takeover_day_is_an_error(self):
        with pytest.raises(T.PlanTableError, match="nothing would take over"):
            self.build(effective_day=date(2027, 3, 1))

    def test_without_a_race_date_the_start_week_is_needed(self):
        with pytest.raises(T.PlanTableError, match="race date"):
            T.build(plan_text(), name="x", effective_day=date(2026, 1, 1))
        b = T.build(plan_text(), name="x", effective_day=date(2026, 1, 1),
                    week1_monday=date(2026, 12, 9), baseline=OWNER)  # a Wednesday: its Monday is used
        assert b.week1_monday == "2026-12-07"

    def test_the_goal_is_the_last_race_and_tune_ups_are_optional(self):
        text = plan_text(6).replace("7.5 km run", "5-K Race", 1)  # week 1's Sunday (6 + 1.5)
        b = T.build(text, name="x", effective_day=date(2026, 1, 1),
                    race_date=date(2027, 1, 15), baseline=OWNER)
        races = [s for s in b.sessions if s.cell.kind == "race"]
        assert len(races) == 2
        tune, goal = races
        assert tune.cell.optional is True and goal.cell.optional is False
        assert b.goal["name"] == "Half Marathon"
        assert any("tune-up race" in w for w in b.warnings)

    def test_a_plan_with_no_race_has_no_goal(self):
        text = plan_text(5).replace("Half Marathon", "9 km run")
        b = T.build(text, name="x", effective_day=date(2026, 1, 1),
                    week1_monday=date(2026, 12, 7), baseline=OWNER)
        assert b.goal is None and any("no race" in w for w in b.warnings)

    def test_too_many_unreadable_cells_refuse_the_plan(self):
        text = plan_text(6).replace("km run", "see notes")
        b = T.build(text, name="x", effective_day=date(2026, 1, 1),
                    race_date=date(2027, 1, 15), baseline=OWNER)
        assert b.refused and "too many" in b.refused

    def test_a_few_unreadable_cells_are_flagged_not_refused(self):
        text = plan_text(6).replace("3 km run or cross", "see notes", 1)
        b = T.build(text, name="x", effective_day=date(2026, 1, 1),
                    race_date=date(2027, 1, 15), baseline=OWNER)
        assert b.refused is None and len(b.unreadable) == 1
        assert any("1 cell not read" in w for w in b.warnings)

    def test_an_explicit_layout_overrides_the_fit(self):
        b = self.build(effective_day=date(2026, 1, 1), layout={6: 6, 1: 1, 3: 3, 2: 2, 5: 5})
        week1 = {s.plan_weekday: date.fromisoformat(s.day).weekday() for s in b.sessions if s.week == 1}
        assert week1[6] == 6  # the long run stays on Sunday
        # ...and the race, which the layout puts on Sunday, is moved to the Friday race date.
        race = next(s for s in b.sessions if s.cell.kind == "race")
        assert race.day == "2027-01-15" and race.placed == "race-date"

    def test_a_layout_outside_the_week_is_an_error(self):
        with pytest.raises(T.PlanTableError, match="between Monday and Sunday"):
            self.build(layout={1: 9})

    def test_the_weekly_summary_adds_up(self):
        b = self.build(effective_day=date(2026, 1, 1))
        w1 = T.weekly_summary(b)[0]
        # Week 1: runs 4.5 + 3 + 4.5 + 7.5 = 19.5 km; cross 35 min.
        assert w1["run_km"] == 19.5 and w1["cross_min"] == 35 and w1["sessions"] == 5

    def test_sports_include_cross_when_a_cross_session_is_on_offer(self):
        assert self.build(effective_day=date(2026, 1, 1)).sports == ["cross", "running"]


def test_describe():
    assert T.describe(T.parse_cell("3.2 km run or cross")) == "Run 3.2 km (or cross)"
    assert T.describe(T.parse_cell("40 min cross")) == "Cross 40 min"
    assert T.describe(T.parse_cell("Half Marathon")) == "Race 21.1 km"
    assert T.describe(T.parse_cell("Rest or easy run")) == "Easy run (optional)"


class TestSeveralSessionsInADay:
    @pytest.mark.parametrize("text", ["Swim 1200 m + Run 35 min", "Bike 90 min then run 20 min"])
    def test_a_cell_can_hold_two_sessions(self, text):
        parts = T.parse_sessions(text)
        assert isinstance(parts, list) and len(parts) == 2

    def test_swim_metres_and_ride_minutes(self):
        swim, ride = T.parse_sessions("Swim 1200 m; Bike 75 min")
        assert (swim.sport, swim.distance_m) == ("swimming", 1200.0)
        assert (ride.sport, ride.duration_s) == ("cycling", 4500.0)

    def test_one_unreadable_part_spoils_the_cell(self):
        assert isinstance(T.parse_sessions("Bike 90 min then something odd"), str)

    def test_a_brick_lands_as_two_sessions_on_one_day(self):
        text = HEADER + "\n" + _week(1, "Rest", "Rest", "Rest", "Rest", "Rest", "Bike 60 min then run 20 min", "Rest")
        text += "\n" + _week(2, *["Rest"] * 7)
        built = T.build(text, name="x", effective_day=date(2026, 1, 1), week1_monday=date(2026, 1, 5), layout={})
        day = [s for s in built.sessions if s.week == 1]
        assert sorted(s.cell.sport for s in day) == ["cycling", "running"]
        assert len({s.day for s in day}) == 1
        assert sorted(s.order for s in day) == [0, 1]

    def test_two_runs_on_a_day_are_added_with_a_warning(self):
        text = HEADER + "\n" + _week(1, "5 km run + 3 km run", *["Rest"] * 6)
        text += "\n" + _week(2, *["Rest"] * 7)
        built = T.build(text, name="x", effective_day=date(2026, 1, 1), week1_monday=date(2026, 1, 5), layout={})
        assert [s.cell.distance_m for s in built.sessions] == [8000.0]
        assert any("added into one" in w for w in built.warnings)


class TestRows:
    ROWS = (
        "week,day,session\n"
        "1,Tue,Easy run 5 km\n"
        "1,Thu,Swim 1500 m\n"
        "1,Thu,Run 30 min\n"
        "1,Sun,Bike 2 h\n"
        "2,Sat,Half Marathon\n"
    )

    def test_one_row_per_session(self):
        g = T.read_plan(self.ROWS)
        assert g.weeks == 2
        assert g.cells[(1, 1)].min_m == 5000.0
        assert g.cells[(1, 3)].sport == "swimming" and g.extra[(1, 3)][0].sport == "running"
        assert g.cells[(1, 6)].duration_s == 7200.0

    def test_a_grid_is_still_a_grid(self):
        assert T.read_plan(plan_text(3)).weeks == 3

    def test_a_unit_column_gives_the_unit(self):
        g = T.read_plan("week,day,sport,amount,unit\n1,1,Run,6,km\n1,2,Swim,2000,m\n")
        assert g.cells[(1, 0)].min_m == 6000.0 and g.cells[(1, 1)].distance_m == 2000.0

    def test_an_amount_without_a_unit_is_unreadable(self):
        g = T.read_plan("week,day,sport,amount,unit\n1,Mon,Run,6,\n1,Tue,Run,4,km\n")
        assert len(g.unreadable) == 1 and "unit" in g.unreadable[0].why
        assert (1, 1) in g.cells

    def test_a_bad_row_is_listed_not_guessed(self):
        g = T.read_plan("week,day,session\n1,Mon,Run 5 km\nx,Tue,Run 5 km\n1,Wed,see coach\n")
        assert len(g.unreadable) == 2 and list(g.cells) == [(1, 0)]

    def test_semicolons_and_tabs(self):
        assert T.read_plan("week;day;session\n1;Mon;Run 5 km\n").cells[(1, 0)].min_m == 5000.0
        assert T.read_plan("week\tday\tsession\n1\tMon\tRun 5 km\n").cells[(1, 0)].min_m == 5000.0

    DATED = (
        "Date,Title,Type,Description,PlannedDuration,PlannedDistanceInMeters\n"
        "2026-12-02,Easy,Run,steady,,8000\n"
        "2026-12-03,Spin,Bike,zone 2,1.5,\n"
        "2026-12-10,Race day,Run,Half Marathon,,\n"
        "12/04/2026,Odd,Run,,,\n"
    )

    def test_dated_rows_keep_their_own_days(self):
        g = T.read_plan(self.DATED)
        assert g.week1_monday == date(2026, 11, 30)
        assert g.cells[(1, 2)].distance_m == 8000.0       # Wed 2 Dec: a run of 8000 m
        assert g.cells[(1, 3)].duration_s == 5400.0        # Thu 3 Dec: 1.5 h
        assert len(g.unreadable) == 1 and "2026-12-01" in g.unreadable[0].why

    def test_a_dated_plan_ignores_the_race_date_and_the_layout_fit(self):
        built = T.build(self.DATED, name="x", effective_day=date(2026, 12, 1),
                        race_date=date(2027, 3, 1), baseline=OWNER)
        assert built.week1_monday == "2026-11-30"
        assert sorted(s.day for s in built.sessions)[:2] == ["2026-12-02", "2026-12-03"]
        assert built.layout == {wd: wd for wd in range(7)}


class TestPlanCheckCommand:
    def test_it_reports_and_exits_nonzero_for_unread_cells(self, tmp_path, capsys):
        from odeda.cli import main

        f = tmp_path / "p.csv"
        f.write_text("week,day,session\n1,Tue,Run 5 km\n1,Thu,mystery\n", encoding="utf-8")
        assert main(["plan-check", str(f), "--week1-monday", "2026-12-07"]) == 1
        out = capsys.readouterr().out
        assert "NOT READ week 1 Thu" in out and "5.0" in out

    def test_a_clean_file_exits_zero(self, tmp_path, capsys):
        from odeda.cli import main

        f = tmp_path / "p.csv"
        f.write_text("week,day,session\n1,Tue,Run 5 km\n", encoding="utf-8")
        assert main(["plan-check", str(f), "--week1-monday", "2026-12-07"]) == 0
