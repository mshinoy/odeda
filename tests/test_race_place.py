"""The race's place and time zone come from the goal race, not from the code (T177, D43)."""

from __future__ import annotations

import datetime as dt
from dataclasses import replace
from datetime import date
from urllib.parse import parse_qs, urlparse

import fitgen
import pytest
from conftest import add_calendar_race
from fastapi.testclient import TestClient

from odeda import race_place
from odeda.analytics import plan as plan_mod
from odeda.analytics import race_weather as R
from odeda.api.server import create_app
from odeda.ingest import fitfile, ics, plan_ics, plan_upload
from test_race_weather import NOW, USABLE, FakeArchive


@pytest.fixture
def client(settings, store, fake_ui):
    return TestClient(create_app(replace(settings, ui_dir=fake_ui)))


def query(url: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


class TestSavedPlace:
    def test_the_settings_field_saves_and_reads_back(self, client):
        assert client.get("/api/race/place").json()["saved"] == {
            "name": None, "timezone": None, "lat": None, "lon": None}
        r = client.put("/api/race/place", json={
            "name": "Mumbai", "timezone": "Asia/Kolkata", "lat": 19.08, "lon": 72.88})
        assert r.status_code == 200
        body = client.get("/api/race/place").json()
        assert body["saved"] == {"name": "Mumbai", "timezone": "Asia/Kolkata",
                                 "lat": 19.08, "lon": 72.88}
        assert body["timezone"] == {"value": "Asia/Kolkata", "source": "settings"}
        assert body["complete"] is True

    def test_a_bad_zone_or_half_a_point_is_a_four_hundred(self, client):
        assert client.put("/api/race/place", json={"timezone": "Mars/Base"}).status_code == 400
        assert client.put("/api/race/place", json={"lat": 10.0}).status_code == 400
        assert client.put("/api/race/place", json={"lat": 95.0, "lon": 0}).status_code == 400

    def test_clearing_it_goes_back_to_unset(self, client):
        client.put("/api/race/place", json={"name": "X", "timezone": "Asia/Kolkata",
                                            "lat": 1, "lon": 2})
        client.put("/api/race/place", json={})
        assert client.get("/api/race/place").json()["complete"] is False

    def test_lookup_returns_matches_and_sends_only_the_name(self, monkeypatch):
        seen = []

        class Geo:
            def get_json(self, url):
                seen.append(url)
                return {"results": [{"name": "Doha", "country": "Qatar", "latitude": 25.28,
                                     "longitude": 51.53, "timezone": "Asia/Qatar"}, {"x": 1}]}

        out = race_place.lookup("Doha", Geo())
        assert out == [{"name": "Doha, Qatar", "lat": 25.28, "lon": 51.53,
                        "timezone": "Asia/Qatar"}]
        assert set(query(seen[0])) == {"name", "count", "language", "format"}


class TestResolution:
    def test_the_calendar_event_wins_over_settings(self, store):
        add_calendar_race(store, location="Hyde Park, London", tzid="Europe/London",
                          geo=(51.5073, -0.1657))
        race_place.save(store, "Doha", "Asia/Qatar", 25.32, 51.53)
        got = race_place.resolve(store, plan_mod.goal_race(store, date(2026, 12, 1)))
        assert (got["name"], got["timezone"], got["lat"], got["lon"]) == (
            "Hyde Park, London", "Europe/London", 51.5073, -0.1657)
        assert got["timezone_from"] == got["lat_from"] == "calendar"

    def test_an_event_with_no_place_falls_back_to_settings(self, store):
        add_calendar_race(store)
        race_place.save(store, "Mumbai", "Asia/Kolkata", 19.08, 72.88)
        got = race_place.resolve(store, plan_mod.goal_race(store, date(2026, 12, 1)))
        assert (got["timezone"], got["lat"], got["timezone_from"]) == ("Asia/Kolkata", 19.08, "settings")

    def test_with_neither_the_zone_is_the_owners_and_the_point_is_missing(self, store, monkeypatch):
        monkeypatch.setenv("TZ", "Europe/Paris")
        add_calendar_race(store)
        got = race_place.resolve(store, plan_mod.goal_race(store, date(2026, 12, 1)))
        assert got["timezone"] == "Europe/Paris" and got["timezone_from"] == "owner"
        assert got["lat"] is None and got["complete"] is False

    def test_the_goal_race_carries_its_zone(self, store):
        add_calendar_race(store, tzid="Europe/London")
        assert plan_mod.goal_race(store, date(2026, 12, 1))["timezone"] == "Europe/London"

    def test_an_unknown_zone_in_a_calendar_is_ignored_not_trusted(self, store):
        add_calendar_race(store, tzid="Not/AZone")
        race_place.save(store, None, "Asia/Kolkata", None, None)
        assert race_place.timezone_for(store, plan_mod.goal_race(store, date(2026, 12, 1))) == "Asia/Kolkata"

    def test_an_install_with_doha_weather_kept_keeps_doha(self, store):
        store.set_setting("race_weather", "{}")
        assert race_place.adopt_legacy(store) is True
        assert race_place.saved(store) == {"name": "Doha", "timezone": "Asia/Qatar",
                                           "lat": 25.32, "lon": 51.53}
        race_place.save(store, None, None, None, None)
        assert race_place.adopt_legacy(store) is False  # once: a cleared place stays cleared

    def test_a_new_install_is_left_unset(self, store):
        assert race_place.adopt_legacy(store) is False
        assert race_place.saved(store)["lat"] is None


class TestCalendarCapture:
    FEED = (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
        "BEGIN:VEVENT\r\nUID:race\r\nDTSTART;TZID=Asia/Kolkata:20270110T060000\r\n"
        "SUMMARY:RACE: Mumbai Half\r\nLOCATION:Marine Drive\\, Mumbai\r\n"
        "GEO:18.9432;72.8236\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nUID:nogeo\r\nDTSTART:20270111T010000Z\r\nSUMMARY:Run\r\n"
        "GEO:not;numbers\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    )

    def test_location_zone_and_point_are_read(self):
        events = {e.uid: e for e in ics.parse_events(self.FEED, ics.ZoneInfo("Asia/Qatar"))}
        race = events["race"]
        assert (race.location, race.tzid, race.geo) == (
            "Marine Drive, Mumbai", "Asia/Kolkata", (18.9432, 72.8236))
        assert events["nogeo"].geo is None and events["nogeo"].tzid == ""

    def test_a_sync_stores_them_and_the_race_reads_them(self, store):
        class Feed:
            def get(self, url, headers):
                return plan_ics.FeedResponse(200, {"Content-Type": "text/calendar"}, TestCalendarCapture.FEED)

        plan_ics.set_source(store, "https://example.test/x.ics", "T")
        plan_ics.sync_plan(store, Feed(), today=date(2026, 12, 1))
        race = plan_mod.goal_race(store, date(2026, 12, 1))
        assert race["timezone"] == "Asia/Kolkata"
        got = race_place.resolve(store, race)
        assert (got["name"], got["lat"], got["lon"]) == ("Marine Drive, Mumbai", 18.9432, 72.8236)
        assert race_place.calendar_timezone(store) == "Asia/Kolkata"


UTC_FEED = (
    "BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"
    "BEGIN:VEVENT\r\nUID:a\r\nDTSTART:20270110T003000Z\r\nDTEND:20270110T013000Z\r\n"
    "SUMMARY:Easy run 8 km\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
)


class TestUpload:
    @pytest.mark.parametrize("zone, clock", [
        ("Asia/Qatar", "03:30:00"), ("Europe/London", "00:30:00"), ("Asia/Kolkata", "06:00:00")])
    def test_the_file_is_read_in_the_races_zone(self, store, zone, clock):
        race_place.save(store, None, zone, None, None)
        _, rows = plan_upload.read_plan(UTC_FEED, date(2026, 12, 1), race_place.calendar_timezone(store))
        assert rows[0].day == "2027-01-10" and rows[0].start_local.endswith(clock)

    def test_the_owner_zone_is_used_when_no_place_is_set(self, store, monkeypatch):
        monkeypatch.setenv("TZ", "Asia/Qatar")
        assert race_place.calendar_timezone(store) == "Asia/Qatar"  # what it was before, for Doha

    def test_preview_and_apply_use_it(self, store):
        race_place.save(store, None, "Asia/Kolkata", None, None)
        out = plan_upload.apply(store, UTC_FEED, "2027-01-01", today=date(2026, 12, 1))
        assert out
        assert store.scalar("SELECT start_local FROM plan_sessions WHERE uid = 'a'") == "2027-01-10T06:00:00"


class TestFitOffset:
    @pytest.fixture
    def fit(self, tmp_path):
        start = dt.datetime(2026, 9, 20, 6, 0, 0, tzinfo=dt.timezone.utc)
        return fitgen.write_fit(tmp_path / "run.fit", start, fitgen.steady_run(start))

    @pytest.mark.parametrize("zone, local", [
        ("Asia/Qatar", "2026-09-20T09:00:00"),      # +3, as before
        ("Asia/Kolkata", "2026-09-20T11:30:00"),    # +5.5
        ("Europe/London", "2026-09-20T07:00:00"),   # +1 in September (summer time)
    ])
    def test_the_default_offset_is_the_race_zones(self, store, fit, zone, local):
        race_place.save(store, None, zone, None, None)
        assert fitfile.import_fit_file(store, fit)["imported"] is True
        assert store.scalar("SELECT start_time_local FROM activities") == local

    def test_an_explicit_offset_still_wins(self, store, fit):
        race_place.save(store, None, "Asia/Kolkata", None, None)
        fitfile.import_fit_file(store, fit, tz_offset_hours=3.0)
        assert store.scalar("SELECT start_time_local FROM activities") == "2026-09-20T09:00:00"


class TestWeatherForAnyPlace:
    def test_doha_gives_the_urls_it_always_did(self, store):
        add_calendar_race(store)
        race_place.save(store, "Doha", "Asia/Qatar", 25.32, 51.53)
        fake = FakeArchive()
        R.refresh(store, fake, today=date(2027, 1, 5), now=NOW, pause_s=0)
        forecast = [u for u in fake.urls if "//api.open-meteo.com" in u][0]
        q = query(forecast)
        assert (q["latitude"], q["longitude"], q["timezone"]) == ("25.32", "51.53", "Asia/Qatar")
        assert (q["start_date"], q["end_date"]) == ("2027-01-15", "2027-01-15")

    @pytest.mark.parametrize("zone, lat, lon, la, lo", [
        ("Europe/London", 51.5074, -0.1278, "51.51", "-0.13"),
        ("Asia/Kolkata", 19.076, 72.8777, "19.08", "72.88")])
    def test_another_place_flows_into_the_request(self, store, zone, lat, lon, la, lo):
        add_calendar_race(store)
        race_place.save(store, "Elsewhere", zone, lat, lon)
        fake = FakeArchive()
        R.refresh(store, fake, today=date(2026, 12, 10), now=NOW, pause_s=0)
        assert fake.urls and all(
            query(u)["timezone"] == zone and query(u)["latitude"] == la and query(u)["longitude"] == lo
            for u in fake.urls)
        card = R.compute_race_weather(store, date(2026, 12, 10), NOW, effect=USABLE)
        assert card["place"] == "Elsewhere" and card["mode"] == "typical"

    def test_the_event_point_is_used_with_nothing_in_settings(self, store):
        add_calendar_race(store, location="Hyde Park", tzid="Europe/London", geo=(51.5, -0.16))
        fake = FakeArchive()
        R.refresh(store, fake, today=date(2026, 12, 10), now=NOW, pause_s=0)
        assert query(fake.urls[0])["latitude"] == "51.50"
        assert query(fake.urls[0])["timezone"] == "Europe/London"

    def test_no_place_anywhere_says_so_and_asks_for_nothing(self, store):
        add_calendar_race(store)
        fake = FakeArchive()
        out = R.refresh(store, fake, today=date(2026, 12, 10), now=NOW, pause_s=0)
        assert out == {"state": "skipped", "message": race_place.NOT_SET} and fake.urls == []
        card = R.compute_race_weather(store, date(2026, 12, 10), NOW)
        assert card["notes"] == [race_place.NOT_SET] and card["weather"] is None
        assert card["race"]["name"]

    def test_changing_the_place_refetches(self, store):
        add_calendar_race(store)
        race_place.save(store, "Doha", "Asia/Qatar", 25.32, 51.53)
        R.refresh(store, FakeArchive(), today=date(2026, 12, 10), now=NOW, pause_s=0)
        race_place.save(store, "London", "Europe/London", 51.5, -0.12)
        fake = FakeArchive()
        R.refresh(store, fake, today=date(2026, 12, 10), now=NOW, pause_s=0)
        assert len(fake.urls) == 15 and query(fake.urls[0])["latitude"] == "51.50"
        # The card never shows the old place's readings under the new one.
        assert R.compute_race_weather(store, date(2026, 12, 10), NOW, effect=USABLE)["place"] == "London"

    def test_readings_kept_before_the_place_was_kept_still_show(self, store):
        """What an upgraded install holds: Doha weather with no place note in it."""
        import json
        add_calendar_race(store)
        race_place.save(store, "Doha", "Asia/Qatar", 25.32, 51.53)
        R.refresh(store, FakeArchive(), today=date(2026, 12, 10), now=NOW, pause_s=0)
        kept = json.loads(store.get_setting("race_weather"))
        del kept["place"]
        store.set_setting("race_weather", json.dumps(kept))
        assert R.compute_race_weather(store, date(2026, 12, 10), NOW, effect=USABLE)["weather"]

    def test_those_old_readings_are_doha_s_and_nobody_else_s(self, store):
        import json
        add_calendar_race(store)
        race_place.save(store, "Doha", "Asia/Qatar", 25.32, 51.53)
        R.refresh(store, FakeArchive(), today=date(2026, 12, 10), now=NOW, pause_s=0)
        kept = json.loads(store.get_setting("race_weather"))
        del kept["place"]
        store.set_setting("race_weather", json.dumps(kept))
        race_place.save(store, "Mumbai", "Asia/Kolkata", 19.08, 72.88)
        card = R.compute_race_weather(store, date(2026, 12, 10), NOW, effect=USABLE)
        assert card["weather"] is None and card["place"] == "Mumbai"
