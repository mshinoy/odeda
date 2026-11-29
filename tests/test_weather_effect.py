"""What heat does to pace: a regression, tested on runs whose true effect is known."""

from __future__ import annotations

import random
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from odeda.analytics import weather_effect as W
from odeda.api.server import create_app

START = date(2026, 1, 1)


def _run(store, i, temp, pace, km=8.0, hr=150.0, dew=None, day=None):
    day = day or (START + timedelta(days=i)).isoformat()
    aid = f"r{i}"
    store.upsert("activities", ["activity_id"], {
        "activity_id": aid, "day": day, "start_time_local": f"{day}T06:00:00",
        "activity_type": "running", "activity_name": "Run", "distance_m": km * 1000.0,
        "moving_time_s": pace * km, "duration_s": pace * km, "avg_hr": hr,
    })
    store.upsert("activity_weather", ["activity_id"], {
        "activity_id": aid, "fetched_at": "2026-11-29T00:00:00Z", "source": "archive",
        "lat": 25.3, "lon": 51.5, "temp_c": temp, "dew_point_c": dew if dew is not None else temp - 8,
    })
    store.conn.commit()


def _seed(store, n=60, per_degree=3.0, noise=4.0, seed=1):
    """Pace = 360 + 3 s/km per °C, plus a little noise. Temperatures from 12 to 42."""
    rng = random.Random(seed)
    for i in range(n):
        temp = 12.0 + 30.0 * rng.random()
        _run(store, i, temp, 360.0 + per_degree * temp + rng.gauss(0, noise))


class TestOls:
    def test_recovers_a_known_line(self):
        x = [[1.0, t] for t in range(10)]
        y = [5.0 + 2.0 * t for t in range(10)]
        beta, se = W.ols(x, y)
        assert beta == pytest.approx([5.0, 2.0])
        assert se == pytest.approx([0.0, 0.0], abs=1e-9)

    def test_identical_columns_cannot_be_fitted(self):
        assert W.ols([[1.0, 2.0, 2.0]] * 5, [1, 2, 3, 4, 5]) is None

    def test_no_spare_degrees_of_freedom_is_none(self):
        assert W.ols([[1.0, 1.0], [1.0, 2.0]], [1.0, 2.0]) is None


class TestFit:
    def test_finds_the_true_effect(self, store):
        _seed(store)
        fit = W.fit_slope(W.load_runs(store), "pace", "temp")
        assert fit["usable"] is True
        assert fit["slope"] == pytest.approx(3.0, abs=0.4)
        assert fit["n"] == 60

    def test_too_few_runs_says_so(self, store):
        _seed(store, n=10)
        fit = W.fit_slope(W.load_runs(store), "pace", "temp")
        assert fit["usable"] is False and "at least 20" in fit["reason"]

    def test_a_narrow_spread_of_weather_says_so(self, store):
        for i in range(30):
            _run(store, i, 25.0 + (i % 3), 400.0 + i)
        fit = W.fit_slope(W.load_runs(store), "pace", "temp")
        assert fit["usable"] is False and "barely varied" in fit["reason"]

    def test_noise_with_no_effect_is_not_called_an_effect(self, store):
        rng = random.Random(7)
        for i in range(40):
            _run(store, i, 12.0 + 30.0 * rng.random(), 400.0 + rng.gauss(0, 25.0))
        fit = W.fit_slope(W.load_runs(store), "pace", "temp")
        assert fit["usable"] is False

    def test_a_longer_run_is_not_blamed_on_the_weather(self, store):
        """Hot days here are also the long ones. Distance is controlled for, so its cost is
        not put down to heat: pace = 400 + 20 s/km per ln(km), and no effect from weather."""
        import math

        rng = random.Random(3)
        for i in range(60):
            temp = 12.0 + 30.0 * rng.random()
            km = max(3.5, 4.0 + (temp - 12.0) * 0.4 + rng.gauss(0, 1.5))  # hotter, so longer
            _run(store, i, temp, 400.0 + 20.0 * math.log(km) + rng.gauss(0, 2.0), km=km)
        fit = W.fit_slope(W.load_runs(store), "pace", "temp")
        assert abs(fit["slope"]) < 0.5

    def test_the_time_of_year_is_controlled_for(self, store):
        """Fitness improves 1.2 s/km a day while the weather also warms up. There is no heat
        effect in these runs, so the slope must not pick up the fitness gain."""
        rng = random.Random(5)
        for i in range(120):
            temp = 12.0 + 0.25 * i + rng.gauss(0, 4.0)
            _run(store, i, temp, 560.0 - 1.2 * i + rng.gauss(0, 2.0))
        fit = W.fit_slope(W.load_runs(store), "pace", "temp")
        assert abs(fit["slope"]) < 1.0
        # Without the control the same data would read as heat making you faster.
        runs = W.load_runs(store)
        naive = W.ols([[1.0, r["temp"]] for r in runs], [r["pace"] for r in runs])[0][1]
        assert naive < -2.0


class TestAdjust:
    def test_a_warm_run_moves_to_the_cool_day_pace(self):
        # 35 °C is 20 above the 15 °C reference: 20 x 3 = 60 s/km faster.
        assert W.adjusted_pace(400.0, 35.0, 3.0) == pytest.approx(340.0)

    def test_a_cool_run_is_left_alone(self):
        assert W.adjusted_pace(400.0, 10.0, 3.0) == 400.0

    def test_a_slope_the_wrong_way_round_is_not_applied(self):
        assert W.adjusted_pace(400.0, 35.0, -1.0) == 400.0
        assert W.adjusted_pace(400.0, 35.0, None) == 400.0


class TestEffect:
    def test_the_whole_answer(self, store):
        _seed(store)
        out = W.compute_effect(store)
        assert out["runs_used"] == 60 and out["reference_c"] == 15.0
        assert out["pace"]["temp"]["usable"] is True
        assert len(out["bands"]) == 4 and sum(b["n"] for b in out["bands"]) == 60
        assert len(out["adjusted"]) == 60
        hot = max(out["adjusted"], key=lambda r: r["temp_c"])
        assert hot["adjusted_pace_s_per_km"] < hot["pace_s_per_km"]

    def test_no_adjusted_paces_when_the_effect_is_not_shown(self, store):
        _seed(store, n=10)
        assert W.compute_effect(store)["adjusted"] == []

    def test_empty_database(self, store):
        out = W.compute_effect(store)
        assert out["runs_used"] == 0 and out["temp_range_c"] is None and out["adjusted"] == []

    def test_bands_use_the_plain_medians(self, store):
        for i, (t, p) in enumerate([(18, 480), (19, 500), (30, 520), (31, 540), (40, 600)]):
            _run(store, i, t, p)
        by = {b["label"]: b for b in W.bands(W.load_runs(store))}
        assert by["under 20 °C"]["median_pace_s_per_km"] == 490.0
        assert by["26 to 32 °C"]["median_pace_s_per_km"] == 530.0
        assert by["32 °C and over"]["median_pace_s_per_km"] == 600.0
        assert by["32 °C and over"]["n"] == 1

    def test_a_short_run_is_left_out(self, store):
        _run(store, 0, 30.0, 400.0, km=2.0)
        assert W.load_runs(store) == []


def test_endpoint(settings, store):
    _seed(store)
    with TestClient(create_app(settings)) as client:
        body = client.get("/api/weather/effect").json()
    assert body["runs_used"] == 60 and body["pace"]["temp"]["usable"] is True
