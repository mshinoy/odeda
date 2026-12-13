"""The text the server writes follows the unit chosen for each measure. Every expected
string is worked out by hand from the exact definitions (1 mile = 1609.344 m, 1 lb =
0.45359237 kg, F = C x 9/5 + 32), so a wrong factor fails here and not on someone's page."""

from __future__ import annotations

from odeda import basics, units
from odeda.analytics import detail, digest, performance as perf, readiness, weather_effect

IMP = units.IMPERIAL
MIX = units.choices_for("metric", {"distance": "mi", "temperature": "F"})  # miles and °F, pace per km


class TestIntervalWording:
    STEP = {"target_type": "SPEED", "target_low": 3.0, "target_high": 1000 / 300}

    def test_a_pace_target_in_each_unit(self):
        # 1000/3.3333 = 300 s/km = 5:00; 1000/3.0 = 333.3 s/km = 5:33.
        assert detail.target_text(self.STEP) == "5:00-5:33 /km"
        # x 1.609344 = 482.8 s = 8:03 and 536.4 s = 8:56 per mile.
        assert detail.target_text(self.STEP, IMP) == "8:03-8:56 /mi"
        # Miles for distance only leaves pace per km.
        assert detail.target_text(self.STEP, MIX) == "5:00-5:33 /km"

    def test_no_slower_limit(self):
        step = {"target_type": "SPEED", "target_low": 0, "target_high": 1000 / 300}
        assert detail.target_text(step, IMP) == "faster than 8:03 /mi"

    def test_how_far_off_the_target(self):
        # 2.8 m/s is 357.1 s/km against 333.3 at the slow edge: 23.8 s/km, 38.3 s per mile.
        assert detail._verdict("SPEED", (3.0, 3.4), 2.8) == ("low", "0:24 /km slow")
        assert detail._verdict("SPEED", (3.0, 3.4), 2.8, IMP) == ("low", "0:38 /mi slow")

    def test_a_planned_distance(self):
        step = {"duration_type": "DISTANCE", "duration_value": 800}
        assert detail.planned_text(step) == "800 m"
        assert detail.planned_text(step, MIX) == "0.50 mi"  # 800 / 1609.344

    def test_a_lap_pace(self):
        laps = [{"lap_index": 1, "duration_s": 300.0, "distance_m": 1000.0}]
        assert detail.judge_laps(laps, [], [])[0]["pace"] == "5:00/km"
        assert detail.judge_laps(laps, [], [], IMP)[0]["pace"] == "8:03/mi"

    def test_pace_str_rolls_over_and_follows_the_pace_unit(self):
        assert perf.pace_str(299.6) == "5:00/km"
        assert perf.pace_str(479.6 / 1.609344, IMP) == "8:00/mi"
        assert perf.pace_str(300, MIX) == "5:00/km"
        assert perf.pace_str(300, units.choices_for("metric", {"pace": "min/mi"})) == "8:03/mi"


class TestRaceProjection:
    def test_the_projected_pace_follows_the_pace_unit(self):
        bests = [{"distance_m": 10000.0, "seconds": 3000.0, "label": "10K", "time": "50:00", "day": "2026-10-01"}]
        metric = readiness.project_race_time(bests, 10000.0)
        assert metric["projected_pace"] == "5:00/km"
        assert readiness.project_race_time(bests, 10000.0, IMP)["projected_pace"] == "8:03/mi"


class TestWeatherBands:
    def test_labels_in_celsius_and_fahrenheit(self):
        assert weather_effect.band_label(None, 20.0) == "under 20 °C"
        assert weather_effect.band_label(None, 20.0, IMP) == "under 68 °F"
        assert weather_effect.band_label(20.0, 26.0, IMP) == "68 to 79 °F"  # 78.8 rounds up
        assert weather_effect.band_label(32.0, None, IMP) == "90 °F and over"  # 89.6
        assert weather_effect.band_label(26.0, 32.0, MIX) == "79 to 90 °F"


class TestDigestWeight:
    def test_weight_in_the_unit_chosen(self):
        assert digest._weight(74.4) == "74.4 kg"
        # 74.4 / 0.45359237 = 164.02 lb
        assert digest._weight(74.4, IMP) == "164.0 lb"
        assert digest._weight(0.45359237, units.choices_for("metric", {"weight": "lb"})) == "1.0 lb"


class TestSettingsFlow:
    def test_a_saved_choice_reaches_the_server_wording(self, store):
        basics.save_units(store, measures={"pace": "min/mi"})
        assert perf.pace_str(300, basics.current_units(store)) == "8:03/mi"


class TestPlanLine:
    def test_a_session_line_in_km_or_miles(self):
        from odeda.plan import table as T

        cell = T.Cell(text="4 mi", sport=T.SPORT_RUN, kind="easy", min_m=6437.376)  # 4 mi exactly
        assert T.describe(cell) == "Easy run 6.4 km"
        assert T.describe(cell, IMP) == "Easy run 4 mi"
        assert T.describe(cell, MIX) == "Easy run 4 mi"
