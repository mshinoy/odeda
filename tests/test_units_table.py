"""The units table: every measure, unit and exact factor, checked against the shared file
`frontend/src/lib/unitsTable.json` that the page's own test reads too, so Python and
TypeScript cannot drift. The expected numbers in the file were worked out by hand (1 mile =
1609.344 m, 1 ft = 0.3048 m, 1 lb = 0.45359237 kg, F = C x 9/5 + 32), not read from code."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from odeda import units

SHARED = json.loads(
    (Path(__file__).parent.parent / "frontend" / "src" / "lib" / "unitsTable.json").read_text()
)
CASES = SHARED["cases"]


def _close(a: float, b: float, rel: float = 1e-9) -> bool:
    return math.isclose(a, b, rel_tol=rel, abs_tol=1e-12)


class TestSameTableAsTheShare:
    def test_same_measures_and_units(self):
        assert list(units.TABLE) == list(SHARED["measures"])
        for measure, body in SHARED["measures"].items():
            assert list(units.TABLE[measure]) == list(body["units"]), measure
            assert units.BASE[measure] == body["base"], measure

    @pytest.mark.parametrize("measure", list(SHARED["measures"]))
    def test_same_factors_labels_and_words(self, measure):
        for key, want in SHARED["measures"][measure]["units"].items():
            got = units.TABLE[measure][key]
            assert (got.kind, got.label, got.word) == (want["kind"], want["label"], want["word"])
            if want["kind"] == "linear":
                assert _close(got.base_per_unit, want["base_per_unit"], 1e-15), (measure, key)
            elif want["kind"] == "pace":
                assert got.metres == want["metres"]
            else:
                assert (got.scale, got.offset) == (want["scale"], want["offset"])

    def test_same_presets(self):
        for name in ("metric", "imperial"):
            assert units.PRESETS[name] == {
                m: body["presets"][name] for m, body in SHARED["measures"].items()
            }

    def test_the_exact_definitions(self):
        assert units.METRES_PER_MILE == 1609.344
        assert units.METRES_PER_FOOT == 0.3048
        assert units.KG_PER_POUND == 0.45359237
        assert math.isclose(units.KG_PER_STONE, 6.35029318, rel_tol=1e-15)  # 14 lb
        assert units.MPS_PER_MPH == 0.44704
        assert units.MPS_PER_KNOT == 1852 / 3600
        assert units.MPS_PER_KMH == 1 / 3.6
        assert units.MM_PER_INCH == 25.4
        # 1 mph is exactly 1609.344 m per 3600 s.
        assert math.isclose(units.MPS_PER_MPH, 1609.344 / 3600, rel_tol=1e-15)


class TestHandWorkedCases:
    @pytest.mark.parametrize("case", CASES, ids=lambda c: f"{c['measure']}-{c['unit']}-{c['base']}")
    def test_from_stored_to_shown(self, case):
        spec = units.TABLE[case["measure"]][case["unit"]]
        assert _close(spec.from_base(case["base"]), case["value"])

    @pytest.mark.parametrize("case", CASES, ids=lambda c: f"{c['measure']}-{c['unit']}-{c['base']}")
    def test_and_back_to_stored(self, case):
        spec = units.TABLE[case["measure"]][case["unit"]]
        assert _close(spec.to_base(case["value"]), case["base"])

    @pytest.mark.parametrize("text", SHARED["pace_texts"], ids=lambda t: f"{t['unit']}-{t['seconds_per_km']}")
    def test_pace_text(self, text):
        choices = units.choices_for("metric", {"pace": text["unit"]})
        assert units.format_pace(text["seconds_per_km"], choices) == text["text"]


class TestRoundTrips:
    @pytest.mark.parametrize("measure", list(units.TABLE))
    def test_every_unit_round_trips_within_a_part_in_a_trillion(self, measure):
        for spec in units.TABLE[measure].values():
            for base in (-40.0, -0.5, 0.0, 0.001, 1.0, 7.25, 300.0, 12345.678, 1e9):
                assert math.isclose(
                    spec.to_base(spec.from_base(base)), base, rel_tol=1e-12, abs_tol=1e-9
                ), (measure, spec.key, base)

    def test_zero_stays_zero_except_where_the_scale_has_an_offset(self):
        for measure, specs in units.TABLE.items():
            for spec in specs.values():
                want = 32.0 if spec.key == "F" else 0.0
                assert spec.from_base(0.0) == want

    def test_a_temperature_difference_has_no_offset(self):
        f = units.TABLE["temperature"]["F"]
        assert f.delta_from_base(10) == 18  # 10 C apart is 18 F apart
        assert units.celsius_delta_to_unit(5, "imperial") == 9

    def test_very_large_values_stay_finite_and_exact_enough(self):
        mi = units.TABLE["distance"]["mi"]
        assert math.isclose(mi.from_base(4.0075e10), 4.0075e10 / 1609.344, rel_tol=1e-15)
        assert units.format_pace(1e9, "imperial") == "26822400:00 /mi"  # 1e9 s/km x 1.609344


class TestRoundingRules:
    def test_the_minute_rolls_over_instead_of_showing_sixty_seconds(self):
        # 479.6 s per mile is 7:59.6, which reads 8:00 and never 7:60.
        assert units.format_pace(479.6 / 1.609344, "imperial") == "8:00 /mi"
        assert units.format_pace(299.6, "metric") == "5:00 /km"
        assert units.format_pace(59.5, "metric") == "1:00 /km"

    def test_halves_round_up_the_same_way_as_the_page(self):
        assert [units.round_half_up(x) for x in (0.5, 1.5, 2.5, 358.5, -0.5, -1.5)] == [1, 2, 3, 359, 0, -1]

    def test_missing_zero_and_negative_paces_are_nothing(self):
        assert units.format_pace(None, "imperial") is None
        assert units.format_pace(0, "metric") is None
        assert units.format_pace(-5, "metric") is None

    def test_distances_and_climb_round_for_speech(self):
        assert units.format_distance_km(21.0975, "imperial") == "13.1 mi"
        assert units.format_km_plain(5, "metric") == "5 km"
        assert units.format_km_plain(5, "imperial") == "3.1 mi"


class TestPerMeasureChoices:
    def test_each_measure_uses_its_own_unit(self):
        ch = units.choices_for("metric", {"distance": "mi", "wind": "kn", "weight": "st", "temperature": "F"})
        assert units.km_to_unit(1.609344, ch) == pytest.approx(1.0)
        assert units.pace_to_unit(300, ch) == 300  # pace stayed per km
        assert units.kmh_to_wind(3.6, ch) == pytest.approx(1 / units.MPS_PER_KNOT)
        assert units.kmh_to_unit(36, ch) == 36  # speed stayed km/h
        assert units.kg_to_unit(6.35029318, ch) == pytest.approx(1.0)
        assert units.celsius_to_unit(100, ch) == 212

    def test_a_tool_result_converts_only_the_measures_that_changed(self):
        ch = units.choices_for("metric", {"distance": "mi", "weight": "lb"})
        out = units.localize(
            {"weekly_km_avg": 16.09344, "km_min": 8.04672, "pace_s_per_km": 300.0,
             "weight_kg": 45.359237, "temp_c": 20.0, "wind_kmh": 18.0, "n": 3},
            ch,
        )
        assert out["weekly_miles_avg"] == 10.0 and out["miles_min"] == 5.0
        assert out["weight_lb"] == 100.0
        # Left alone, under their own names:
        assert out["pace_s_per_km"] == 300.0 and out["temp_c"] == 20.0 and out["wind_kmh"] == 18.0
        assert out["n"] == 3 and "weekly_km_avg" not in out and "weight_kg" not in out

    def test_rates_and_percentages_are_never_converted_as_amounts(self):
        ch = units.choices_for("imperial")
        out = units.localize(
            {"load_per_km": 5.0, "watts_per_kg": 3.2, "km_done_pct": 80.0, "km_delta_pct": -4.0,
             "slope_kg_per_week": -0.45359237, "km_per_week": 16.09344, "avg_weekly_km": 8.04672},
            ch,
        )
        assert out["load_per_km"] == 5.0 and out["watts_per_kg"] == 3.2
        assert out["km_done_pct"] == 80.0 and out["km_delta_pct"] == -4.0
        assert out["slope_lb_per_week"] == -1.0
        assert out["miles_per_week"] == 10.0 and out["avg_weekly_miles"] == 5.0

    def test_wind_in_metres_a_second_and_knots(self):
        assert units.localize({"wind_kmh": 36.0}, units.choices_for("metric", {"wind": "m/s"})) == {"wind_ms": 10.0}
        assert units.localize({"gust_kmh": 18.52}, units.choices_for("metric", {"wind": "kn"})) == {"gust_kn": 10.0}

    def test_the_prompt_names_only_what_changed(self):
        assert units.prompt_note(units.choices_for("metric")) == ""
        note = units.prompt_note(units.choices_for("metric", {"weight": "lb"}))
        assert "pounds" in note and "miles" not in note
        assert "miles" in units.prompt_note("imperial")

    def test_unknown_overrides_are_ignored_not_guessed(self):
        assert units.choices_for("metric", {"distance": "furlong", "torque": "nm"}) == units.METRIC
