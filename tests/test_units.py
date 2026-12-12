"""Metric and imperial on the server: the factors, the assistant's view and the server's
own wording. Every expected number is worked out by hand from 1 mile = 1609.344 m and
1 foot = 0.3048 m, not read back from the code."""

from __future__ import annotations

from datetime import date

import pytest

from odeda import basics, units
from odeda.analytics import aggregate, digest, performance as perf, race_review
from odeda.assistant import chat, tools


class TestFactors:
    def test_five_minutes_a_km_is_eight_oh_three_a_mile(self):
        # 300 s/km * 1.609344 = 482.80 s/mi = 8:02.8, which rounds to 8:03.
        assert units.format_pace(300, "imperial") == "8:03 /mi"
        assert units.format_pace(300, "metric") == "5:00 /km"
        assert perf.pace_str(300, "imperial") == "8:03/mi"
        assert perf.pace_str(300) == "5:00/km"

    def test_the_minute_rolls_over_instead_of_showing_sixty_seconds(self):
        # 479.6 s per mile is 298.0 s/km; it must read 8:00, never 7:60.
        assert units.format_pace(479.6 / 1.609344, "imperial") == "8:00 /mi"

    def test_a_half_marathon_is_13_1_miles_and_100_m_of_climb_328_feet(self):
        assert units.km_to_unit(21.0975, "imperial") == pytest.approx(13.1094, abs=1e-4)
        assert units.metres_height_to_unit(100, "imperial") == pytest.approx(328.084, abs=1e-3)
        assert units.celsius_to_unit(22, "imperial") == pytest.approx(71.6)
        assert units.format_km_plain(5, "metric") == "5 km"
        assert units.format_km_plain(5, "imperial") == "3.1 mi"

    def test_a_missing_pace_is_nothing(self):
        assert units.format_pace(None, "imperial") is None
        assert units.format_pace(0, "metric") is None


class TestLocalize:
    result = {
        "km": 10.0,
        "pace_s_per_km": 300.0,
        "climb_m": 100.0,
        "weather": {"temp_c": 22.0, "wind_kmh": 16.09344, "precip_mm": 25.4},
        "weeks": [{"km_per_week": 40.0, "run_pace_s_per_km": 360.0}],
        "distance_m": 1609.344,
        "name": "Long run",
    }

    def test_metric_is_left_alone(self):
        assert units.localize(self.result, "metric") == self.result

    def test_imperial_renames_what_it_converts(self):
        out = units.localize(self.result, "imperial")
        assert out["miles"] == 6.21  # 10 / 1.609344 = 6.2137
        assert out["pace_s_per_mile"] == 482.8
        assert out["climb_ft"] == 328.1
        assert out["weather"] == {"temp_f": 71.6, "wind_mph": 10.0, "precip_in": 1.0}
        assert out["weeks"] == [{"miles_per_week": 24.85, "run_pace_s_per_mile": 579.4}]
        assert out["distance_m"] == 1609.344 and out["distance_miles"] == 1.0
        assert out["name"] == "Long run"
        # Nothing keeps its old name with a new unit's number.
        assert not {"km", "pace_s_per_km", "climb_m", "temp_c"} & set(out)

    def test_the_assistant_is_told_about_miles_only_when_they_are_on(self):
        assert units.prompt_note("metric") == ""
        assert "miles" in units.prompt_note("imperial")


class TestAssistant:
    def test_a_tool_result_follows_the_saved_unit(self, store):
        store.conn.execute(
            "INSERT INTO activities (activity_id, day, start_time_local, activity_type, distance_m, "
            "moving_time_s, duration_s, trimp) VALUES ('a1', '2026-11-01', '2026-11-01 07:00:00', "
            "'running', 10000, 3000, 3000, 0)"
        )
        store.conn.commit()
        metric = tools.call(store, "activity_detail", {"activity_id": "a1"})["result"]
        assert metric["activity"]["km"] == 10.0 and metric["activity"]["pace_s_per_km"] == 300.0
        basics.save_units(store, "imperial")
        imperial = tools.call(store, "activity_detail", {"activity_id": "a1"})["result"]
        assert imperial["activity"]["miles"] == 6.21
        assert imperial["activity"]["pace_s_per_mile"] == 482.8
        assert "km" not in imperial["activity"]

    def test_the_chat_prompt_says_miles_to_an_imperial_athlete(self, store):
        seen = []

        class Echo:
            def step(self, system, messages, specs):
                seen.append(system)
                return type("T", (), {"tool_calls": [], "text": "ok"})()

        chat.run(store, Echo(), [{"role": "user", "content": "how far did I run?"}], date(2026, 11, 1))
        basics.save_units(store, "imperial")
        chat.run(store, Echo(), [{"role": "user", "content": "how far did I run?"}], date(2026, 11, 1))
        assert "reads miles" not in seen[0] and "reads miles" in seen[1]


class TestServerWording:
    def test_a_race_review_paces_and_recovers_in_the_unit_in_force(self):
        plan = race_review.recovery_block(21097.5, 40.0, "imperial")
        easy = [d["title"] for d in plan["plan"] if d["kind"] == "easy"]
        assert easy and all(t.endswith(" mi, conversational") for t in easy)
        assert "for every 1.9 mi raced" in plan["note"]  # 3 km is 1.864 miles
        assert race_review.clock_pace(300, "imperial") == "8:03 /mi"
        assert "for every 3 km raced" in race_review.recovery_block(21097.5, 40.0)["note"]

    def test_extremes_and_efforts_are_worded_in_the_unit_in_force(self):
        assert aggregate._format_extreme(21097.5, "km") == "21.10 km"
        assert aggregate._format_extreme(21097.5, "km", "imperial") == "13.11 mi"
        assert aggregate._format_extreme(100, "m", "imperial") == "328 ft"
        assert aggregate._format_extreme(1000 / 300, "pace", "imperial") == "8:03/mi"

    def test_the_digest_says_miles(self, store):
        assert digest._km(10.0) == "10"
        assert digest._km(10.0, "imperial") == "6.2"
