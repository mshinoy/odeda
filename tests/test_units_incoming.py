"""Every source's data, in the shape it really arrives, and the value that is stored.

Stored units are metres, seconds, m/s, degrees Celsius, millimetres and kilograms, whatever
a source sent. One real-shaped sample per source: the field names and units are those of the
payloads this app receives (the numbers are invented). `docs/units.md` is the table of the
same facts; a unit that is not known is never converted, which these also pin down."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from odeda import units
from odeda.ingest import details, fitbit_export, fitfile, normalize as norm, plan_upload, weather
from odeda.plan import parse as plan_parse

import fitgen


class TestGarminConnectActivity:
    """`/activitylist-service`: metres, seconds, metres per second."""

    SAMPLE = {
        "activityId": 25368677599,
        "activityName": "Morning Cycling",
        "activityType": {"typeKey": "cycling"},
        "startTimeLocal": "2026-12-12 08:00:00",
        "startTimeGMT": "2026-12-12 05:00:00",
        "distance": 44771.01171875,  # metres
        "duration": 8754.1,  # seconds
        "movingDuration": 6973.75,  # seconds
        "averageSpeed": 5.774,  # m/s (20.8 km/h)
        "maxSpeed": 10.643,  # m/s
        "elevationGain": 225.0,  # metres
        "averageHR": 131.0,
    }

    def test_stored_as_it_arrived(self):
        row = norm.normalize_activity(self.SAMPLE)
        assert row["distance_m"] == 44771.01171875
        assert row["duration_s"] == 8754.1 and row["moving_time_s"] == 6973.75
        assert row["avg_speed_mps"] == 5.774 and row["max_speed_mps"] == 10.643
        assert row["elevation_gain_m"] == 225.0


class TestGarminConnectDetails:
    """`/activity-service/.../details`: the descriptors name a `factor` (1000 for seconds, 100
    for metres, 0.1 for m/s) that is NOT applied: the stream values are already seconds,
    metres and m/s, checked against the same activities' distance and time. Applying the
    factor would turn 1258 m into 12.6 m."""

    def test_the_stream_is_taken_as_seconds_metres_and_metres_per_second(self):
        payload = {
            "metricDescriptors": [
                {"metricsIndex": 0, "key": "sumElapsedDuration", "unit": {"factor": 1000.0, "key": "second"}},
                {"metricsIndex": 1, "key": "sumDistance", "unit": {"factor": 100.0, "key": "meter"}},
                {"metricsIndex": 2, "key": "directSpeed", "unit": {"factor": 0.1, "key": "mps"}},
                {"metricsIndex": 3, "key": "directElevation", "unit": {"factor": 100.0, "key": "meter"}},
            ],
            "activityDetailMetrics": [
                {"metrics": [273.0, 1258.58, 4.6, 15.0]},
                {"metrics": [276.0, 1272.4, 4.7, 14.8]},
            ],
        }
        rows = details.normalize_details(payload, "a1")
        assert (rows[0]["elapsed_s"], rows[0]["distance_m"]) == (273.0, 1258.58)
        assert (rows[0]["speed_mps"], rows[0]["altitude_m"]) == (4.6, 15.0)
        # 13.82 m in 3 s is 4.6 m/s: the stream agrees with itself in these units.
        speed = (rows[1]["distance_m"] - rows[0]["distance_m"]) / (rows[1]["elapsed_s"] - rows[0]["elapsed_s"])
        assert speed == pytest.approx(4.607, abs=0.01)


class TestGarminWeight:
    """`/weight-service`: grams."""

    def test_grams_become_kilograms(self):
        payload = {"dailyWeightSummaries": [
            {"summaryDate": "2026-12-12", "allWeightMetrics": [{"weight": 72400.0, "bodyFat": 14.2, "bmi": 22.9}]}
        ]}
        row = norm.normalize_weight(payload)[0]
        assert row["weight_kg"] == 72.4 and row["body_fat_pct"] == 14.2

    def test_a_pound_figure_is_never_guessed_at_here(self):
        # The Garmin service has one unit. 160 is 160 g, not 160 lb: stored, and visibly absurd.
        payload = {"dailyWeightSummaries": [{"summaryDate": "2026-12-12", "allWeightMetrics": [{"weight": 160.0}]}]}
        assert norm.normalize_weight(payload)[0]["weight_kg"] == 0.16


class TestGarminExport:
    """The GDPR export: centimetres, milliseconds, and a speed whose unit is unverified."""

    SAMPLE = {
        "activityId": 1, "name": "Run", "activityType": "running",
        "beginTimestamp": 1797045585000, "startTimeLocal": 1797056385000,
        "distance": 1000000.0,  # 10 km, in centimetres
        "duration": 3000000.0,  # 3000 s, in milliseconds
        "movingDuration": 2990000.0,
        "elevationGain": 12050.0,  # 120.5 m, in centimetres
        "avgSpeed": 3344.0,  # mm/s as the code reads it: 3.344 m/s = 10 km / 2990 s
        "maxSpeed": 4500.0,
    }

    def test_centimetres_and_milliseconds(self):
        row = norm.normalize_export_activity(self.SAMPLE)
        assert row["distance_m"] == 10000.0
        assert row["duration_s"] == 3000.0 and row["moving_time_s"] == 2990.0
        assert row["elevation_gain_m"] == 120.5
        assert row["avg_speed_mps"] == pytest.approx(3.344) and row["max_speed_mps"] == pytest.approx(4.5)

    def test_a_speed_far_from_distance_over_time_is_not_trusted(self):
        # 0.3344 would be 10x out (the unit read wrongly): distance / moving time wins and
        # the max, which has nothing to check it against, is left out rather than guessed.
        row = norm.normalize_export_activity({**self.SAMPLE, "avgSpeed": 334.4, "maxSpeed": 450.0})
        assert row["avg_speed_mps"] == pytest.approx(10000 / 2990)
        assert row["max_speed_mps"] is None

    def test_no_speed_at_all_is_derived_from_distance_and_time(self):
        sample = {k: v for k, v in self.SAMPLE.items() if k not in ("avgSpeed", "maxSpeed")}
        assert norm.normalize_export_activity(sample)["avg_speed_mps"] == pytest.approx(10000 / 2990)


class TestGoogleHealthWeight:
    """Google Health `weightGrams`: grams, always."""

    def test_grams_become_kilograms(self):
        payload = {"dataPoints": [{"weight": {"weightGrams": 72400, "sampleTime": {"physicalTime": "2026-12-12T05:30:00Z"}}}]}
        rows = norm.normalize_health_weight(payload)
        assert rows == [{"day": "2026-12-12", "weight_kg": 72.4}]

    def test_the_helper_is_exact(self):
        assert units.google_health_weight_kg(72400) == 72.4
        assert units.garmin_weight_kg(None) is None


class TestFitbitTakeout:
    """Fitbit's export follows the account's own unit, so the unit is decided from the
    records' arithmetic (weight against BMI), and an undecidable set stays kilograms."""

    KG = [{"date": "2026-12-12", "time": "06:30:00", "weight": 72.4, "bmi": 22.9}]
    LB = [{"date": "2026-12-12", "time": "06:30:00", "weight": 159.6, "bmi": 22.9}]

    def test_kilograms_are_kept(self):
        assert fitbit_export.looks_like_pounds(self.KG) is False

    def test_pounds_are_recognised_and_converted(self):
        assert fitbit_export.looks_like_pounds(self.LB) is True
        rows = norm.normalize_fitbit_weight(fitbit_export.canonical_records(self.LB, True))
        assert rows[0]["weight_kg"] == pytest.approx(159.6 * 0.45359237, abs=0.01)  # 72.39 kg

    def test_an_undecidable_set_is_not_converted(self):
        assert fitbit_export.looks_like_pounds([{"date": "2026-12-12", "weight": 72.4}]) is False

    def test_the_pound_constant_is_the_shared_one(self):
        assert fitbit_export.KG_PER_LB == units.KG_PER_POUND == 0.45359237


class TestFitFile:
    """A real FIT binary read by fitdecode, which applies the profile's scales: distance in
    metres, speed in m/s, altitude in metres."""

    def test_a_fit_file_is_stored_in_si(self, store, tmp_path):
        start = datetime(2026, 12, 12, 5, 0, tzinfo=timezone.utc)
        path = fitgen.write_fit(tmp_path / "a.fit", start, fitgen.steady_run(start, duration_s=2400, speed_mps=3.0))
        fitfile.import_fit_file(store, path, tz_offset_hours=3.0)
        act = store.query("SELECT distance_m, avg_speed_mps FROM activities")[0]
        assert act["distance_m"] == pytest.approx(7200.0)  # 3.0 m/s x 2400 s
        assert act["avg_speed_mps"] == pytest.approx(3.0, abs=0.01)
        sample = store.query("SELECT speed_mps, altitude_m FROM activity_samples ORDER BY elapsed_s LIMIT 1")[0]
        assert sample["speed_mps"] == pytest.approx(3.0) and sample["altitude_m"] == pytest.approx(10.0)


class TestOpenMeteo:
    """Hourly weather: asked for in Celsius, km/h and millimetres, and checked on arrival."""

    START = datetime(2026, 12, 12, 5, 0, tzinfo=timezone.utc)
    END = datetime(2026, 12, 12, 6, 0, tzinfo=timezone.utc)
    NOW = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)

    def body(self, **unit_overrides):
        hourly_units = {**weather.EXPECTED_HOURLY_UNITS, "time": "iso8601", **unit_overrides}
        return {
            "hourly_units": hourly_units,
            "hourly": {
                "time": ["2026-12-12T05:00"],
                "temperature_2m": [21.5], "apparent_temperature": [23.0], "dew_point_2m": [14.0],
                "relative_humidity_2m": [60], "wind_speed_10m": [18.0], "wind_gusts_10m": [30.0],
                "wind_direction_10m": [270], "precipitation": [1.2], "cloud_cover": [40],
            },
        }

    class Transport:
        def __init__(self, body):
            self.body, self.urls = body, []

        def get_json(self, url):
            self.urls.append(url)
            return self.body

    def test_stored_as_celsius_kmh_and_millimetres(self):
        transport = self.Transport(self.body())
        rows, _ = weather.fetch_hours(transport, 25.3, 51.5, self.START, self.END, self.NOW)
        reading = weather.summarise(rows, self.START, self.END)
        assert (reading["temp_c"], reading["dew_point_c"]) == (21.5, 14.0)
        assert (reading["wind_kmh"], reading["gust_kmh"]) == (18.0, 30.0)
        assert reading["precip_mm"] == pytest.approx(1.2)
        # The unit of every measure is named in the request, not left to a default.
        for param in ("wind_speed_unit=kmh", "temperature_unit=celsius", "precipitation_unit=mm"):
            assert param in transport.urls[0]

    @pytest.mark.parametrize(
        "wrong", [{"temperature_2m": "°F"}, {"wind_speed_10m": "mp/h"}, {"precipitation": "inch"}]
    )
    def test_an_answer_in_another_unit_is_refused_not_converted(self, wrong):
        with pytest.raises(weather.WeatherError, match="not"):
            weather.fetch_hours(self.Transport(self.body(**wrong)), 25.3, 51.5, self.START, self.END, self.NOW)


class TestPlansAndCalendars:
    """Calendar text and plan files: distances as written, with the unit named."""

    def test_miles_and_kilometres_in_a_title(self):
        assert plan_parse.parse_event("Long run 7 miles").min_m == pytest.approx(11265.4, abs=0.1)  # 7 x 1609.344
        assert plan_parse.parse_event("Easy 8-10 km").max_m == 10000.0
        assert plan_parse.parse_event("Tempo 3.5-4 mi").min_m == pytest.approx(5632.7, abs=0.1)

    def test_minutes_are_not_miles_and_a_bare_number_is_not_guessed(self):
        assert plan_parse.parse_event("Cross 45 min").min_m is None
        # A bare number carries no unit, so it is left unread rather than taken for either.
        assert plan_parse.parse_event("Run 5").min_m is None

    def test_a_csv_distance_column_is_kilometres(self):
        fmt, rows = plan_upload.read_plan("date,title,distance_km\n2026-12-14,Easy run,6.5\n", date(2026, 12, 13))
        assert fmt == "csv" and rows[0].title == "Easy run 6.5 km"
        assert plan_parse.parse_event(rows[0].title).min_m == 6500.0
        with pytest.raises(plan_upload.PlanUploadError):
            plan_upload.read_plan("date,title,distance_km\n2026-12-14,Easy run,650\n", date(2026, 12, 13))

    def test_a_calendar_hint_in_miles(self):
        hints = plan_parse.parse_hints("GA: fri sport=run dist=18mi kind=long")
        assert hints[4].min_m == pytest.approx(28968.2, abs=0.1)  # 18 x 1609.344


class TestGarminDailySummary:
    """`/usersummary-service`: counts, kilocalories and minutes; no distance or weight."""

    def test_a_floor_count_is_never_taken_from_a_metres_field(self):
        row = norm.normalize_daily_summary({"calendarDate": "2026-12-12", "floorsAscended": 7.0, "totalSteps": 9000})
        assert row["floors"] == 7 and row["steps"] == 9000
        # Only the climb in metres: unknown as floors, so nothing is stored.
        row = norm.normalize_daily_summary({"calendarDate": "2026-12-12", "floorsAscendedInMeters": 21.0})
        assert row["floors"] is None
