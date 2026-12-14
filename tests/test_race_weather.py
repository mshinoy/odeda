"""Race-morning weather and its cost on the finish time (T169), with a fake archive."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from conftest import add_calendar_race
from fastapi.testclient import TestClient

from odeda.analytics import race_weather as R
from odeda.api.server import create_app
from odeda.ingest import auto_sync
from odeda.ingest.weather import WeatherError

RACE = date(2027, 1, 15)
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
# The curve the owner's runs gave: 2.8 s/km per degree, usable.
USABLE = {"pace": {"temp": {"usable": True, "slope": 2.8, "reason": None}}}
HELD = {"pace": {"temp": {"usable": False, "slope": None,
                          "reason": "Needs at least 20 runs with weather; there are 3."}}}


class FakeArchive:
    """Hourly rows for any asked range: temperature = (year % 10) + hour, so the mean over
    the hours 7, 8, 9 is (year % 10) + 8 on every day."""

    def __init__(self, error=None):
        self.urls, self.error = [], error

    def get_json(self, url):
        self.urls.append(url)
        if self.error:
            raise self.error
        q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        first, last = date.fromisoformat(q["start_date"]), date.fromisoformat(q["end_date"])
        times, temp, dew, hum, wind = [], [], [], [], []
        day = first
        while day <= last:
            for hour in range(24):
                times.append(f"{day.isoformat()}T{hour:02d}:00")
                temp.append((day.year % 10) + hour if "archive" in url else 17.0 + hour - 7)
                dew.append(10.0)
                hum.append(60.0)
                wind.append(12.0)
            day += timedelta(days=1)
        return {"hourly": {"time": times, "temperature_2m": temp, "dew_point_2m": dew,
                           "relative_humidity_2m": hum, "wind_speed_10m": wind}}


DOHA = {"lat": 25.32, "lon": 51.53, "timezone": "Asia/Qatar"}


@pytest.fixture
def raced(store):
    """The Doha race with Doha saved as its place, which is what an upgraded install holds."""
    from odeda import race_place

    add_calendar_race(store)
    race_place.save(store, "Doha", "Asia/Qatar", 25.32, 51.53)
    return store


class TestHeatCost:
    def test_the_curve_times_the_degrees_over_15_times_the_kilometres(self, store):
        out = R.heat_cost(store, 21097.5, 18.0, 21.0, USABLE)
        # 2.8 s/km x 3 degrees = 8.4 s/km; x 21.0975 km = 177.2 s. A warm morning, 6 degrees
        # over: 16.8 s/km, 354.4 s.
        assert out["state"] == "cost"
        assert out["per_km_s"] == 8.4 and out["seconds"] == 177.2 and out["seconds_warm"] == 354.4

    def test_at_or_under_15_degrees_there_is_nothing_to_add(self, store):
        out = R.heat_cost(store, 21097.5, 15.0, None, USABLE)
        assert out["state"] == "none" and out["seconds"] == 0.0

    def test_a_curve_held_back_for_thin_data_gives_no_cost_and_says_why(self, store):
        out = R.heat_cost(store, 21097.5, 18.0, None, HELD)
        assert out["state"] == "held_back" and out["seconds"] is None
        assert "20 runs" in out["reason"]

    def test_a_curve_slowing_the_wrong_way_is_not_applied(self, store):
        flat = {"pace": {"temp": {"usable": True, "slope": -1.0, "reason": None}}}
        assert R.heat_cost(store, 21097.5, 18.0, None, flat)["state"] == "held_back"


class TestTypicalSummary:
    def test_median_and_the_spread_of_a_fixed_set(self):
        samples = [{"year": 2020 + i, "temp_c": t, "dew_point_c": 10.0, "humidity_pct": 60.0,
                    "wind_kmh": 12.0} for i, t in enumerate([14, 16, 18, 20, 22])]
        out = R.summarise_typical(samples)
        # Sorted 14..22: the 10th percentile sits 0.4 of the way from 14 to 16, the 90th
        # 0.6 of the way from 20 to 22.
        assert out["temp_c"] == 18 and out["temp_low_c"] == pytest.approx(14.8)
        assert out["temp_high_c"] == pytest.approx(21.2)
        assert out["years"] == 5 and out["samples"] == 5

    def test_nothing_to_summarise(self):
        assert R.summarise_typical([]) is None


class TestFetching:
    def test_a_year_per_call_for_the_race_hours_only(self):
        fake = FakeArchive()
        samples = R.fetch_typical(fake, RACE, [7, 8, 9], date(2026, 12, 10), DOHA)
        assert len(fake.urls) == 15 and len(samples) == 15 * 7
        # 2026: (2026 % 10) + mean of hours 7, 8, 9 = 6 + 8.
        assert {s["temp_c"] for s in samples if s["year"] == 2026} == {14.0}
        assert all("latitude=25.32" in u and "Asia%2FQatar" in u for u in fake.urls)

    def test_this_years_dates_not_yet_in_the_archive_are_not_asked_for(self):
        fake = FakeArchive()
        R.fetch_typical(fake, RACE, [7, 8, 9], date(2027, 1, 12), DOHA)
        assert not any("2027-01" in u for u in fake.urls)

    def test_nothing_personal_is_sent(self, raced):
        fake = FakeArchive()
        R.refresh(raced, fake, today=date(2026, 12, 31), now=NOW, pause_s=0)
        for url in fake.urls:
            assert set(parse_qs(urlparse(url).query)) == {
                "latitude", "longitude", "start_date", "end_date", "hourly", "timezone",
                "wind_speed_unit", "temperature_unit", "precipitation_unit"}


class TestModes:
    def test_typical_conditions_now_labelled_as_not_a_forecast(self, raced):
        fake = FakeArchive()
        out = R.refresh(raced, fake, today=date(2026, 12, 10), now=NOW, pause_s=0)
        assert out["state"] == "done"
        got = R.compute_race_weather(raced, date(2026, 12, 10), NOW, effect=USABLE)
        assert got["mode"] == "typical" and got["label"] == "Typical for this date, not a forecast"
        assert got["days_to_go"] == 36 and got["years"] == 15
        assert got["window"] == "07:00 to 09:59 local"
        assert not any("forecast?" in u for u in fake.urls)

    def test_the_forecast_takes_over_at_the_edge_of_its_reach(self, raced):
        fake = FakeArchive()
        # 16 days out: still the climate, and no forecast is asked for.
        R.refresh(raced, fake, today=date(2026, 12, 30), now=NOW, pause_s=0)
        assert not any("//api.open-meteo.com" in u for u in fake.urls)
        assert R.compute_race_weather(raced, date(2026, 12, 30), NOW, effect=USABLE)["mode"] == "typical"
        # 15 days out: the forecast is fetched, kept and used, with its fetch time.
        later = NOW + timedelta(days=20)
        R.refresh(raced, fake, today=date(2026, 12, 31), now=later, pause_s=0)
        assert any("//api.open-meteo.com" in u for u in fake.urls)
        got = R.compute_race_weather(raced, date(2026, 12, 31), later, effect=USABLE)
        assert got["mode"] == "forecast" and got["label"].startswith("Forecast, fetched 2026-12-30")
        # The fake forecast: 17 °C at 07:00, rising 1 an hour; mean over 7, 8, 9 is 18.
        assert got["weather"]["temp_c"] == 18.0 and got["cost"]["seconds"] == 177.2

    def test_the_climate_is_fetched_once_and_kept(self, raced):
        fake = FakeArchive()
        R.refresh(raced, fake, today=date(2026, 12, 10), now=NOW, pause_s=0)
        calls = len(fake.urls)
        again = R.refresh(raced, fake, today=date(2026, 12, 11), now=NOW, pause_s=0)
        assert again["state"] == "skipped" and len(fake.urls) == calls

    def test_an_old_forecast_falls_back_to_the_climate_and_says_so(self, raced):
        fake = FakeArchive()
        R.refresh(raced, fake, today=date(2026, 12, 31), now=NOW, pause_s=0)
        stale = NOW + timedelta(days=4)
        got = R.compute_race_weather(raced, date(2026, 12, 31), stale, effect=USABLE)
        assert got["mode"] == "typical" and "out of date" in got["notes"][0]

    def test_a_service_failure_keeps_what_was_kept_and_raises_nothing(self, raced):
        R.refresh(raced, FakeArchive(), today=date(2026, 12, 10), now=NOW, pause_s=0)
        out = R.refresh(raced, FakeArchive(WeatherError("down")), today=date(2026, 12, 31),
                        now=NOW, pause_s=0)
        assert out["state"] == "error" and "down" in out["message"]
        assert R.compute_race_weather(raced, date(2026, 12, 31), NOW, effect=USABLE)["mode"] == "typical"

    def test_no_race_means_nothing_to_fetch_or_show(self, store):
        assert R.refresh(store, FakeArchive(), today=date(2026, 12, 10))["state"] == "skipped"
        assert R.compute_race_weather(store, date(2026, 12, 10))["race"] is None

    def test_before_anything_is_kept(self, raced):
        got = R.compute_race_weather(raced, date(2026, 12, 10), NOW, effect=USABLE)
        assert got["mode"] is None and got["weather"] is None and got["notes"]


class TestHeldBackOnRealStore:
    def test_with_too_few_runs_the_weather_shows_with_no_cost(self, raced):
        R.refresh(raced, FakeArchive(), today=date(2026, 12, 10), now=NOW, pause_s=0)
        got = R.compute_race_weather(raced, date(2026, 12, 10), NOW)
        assert got["weather"]["temp_c"] is not None
        assert got["cost"]["state"] == "held_back" and "runs" in got["cost"]["reason"]


class TestDemoNeverCallsTheNetwork:
    def test_the_demo_reads_a_fixed_stand_in(self, raced):
        got = R.compute_race_weather(raced, date(2026, 12, 10), NOW, demo=True, effect=USABLE)
        assert got["mode"] == "typical" and got["weather"]["temp_c"] is not None

    def test_the_sync_step_skips_it_on_a_demo(self, raced, settings, monkeypatch):
        def boom(*a, **k):
            raise AssertionError("the demo reached for the network")

        monkeypatch.setattr(R, "refresh", boom)
        monkeypatch.setattr("odeda.ingest.weather.sync_weather",
                            lambda store: {"state": "done", "message": "ok", "fetched": 0, "left": 0})
        out = auto_sync.sync_weather(raced, replace(settings, demo=True))
        assert out["state"] == "skipped"

    def test_the_route_on_a_demo(self, settings, fake_ui, store):
        add_calendar_race(store)
        client = TestClient(create_app(replace(settings, ui_dir=fake_ui, demo=True)))
        body = client.get("/api/race/weather").json()
        assert body["mode"] == "typical" and body["race"]["date"] == "2027-01-15"


def test_the_route_reads_the_kept_copy(settings, fake_ui, store):
    add_calendar_race(store)
    store.set_setting(R.SETTING_KEY, json.dumps({
        "race_date": "2027-01-15", "hours": [7, 8, 9],
        "typical": {"fetched_at": "2026-12-10T12:00:00Z", "samples": [
            {"year": 2025, "temp_c": 17.0, "dew_point_c": 9.0, "humidity_pct": 60.0,
             "wind_kmh": 10.0}]},
    }))
    client = TestClient(create_app(replace(settings, ui_dir=fake_ui)))
    body = client.get("/api/race/weather").json()
    assert body["mode"] == "typical" and body["weather"]["temp_c"] == 17.0
    assert body["cost"]["state"] == "held_back"
