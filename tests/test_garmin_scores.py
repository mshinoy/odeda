"""Garmin's own scores: parsed, stored beside Odeda's, never mixed in."""

from __future__ import annotations

import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from odeda.analytics import garmin_view as GV
from odeda.api.server import create_app
from odeda.ingest import garmin_scores as G

RACES = [{"userId": 1, "calendarDate": "2026-09-01", "time5K": 1542, "time10K": 3404,
          "timeHalfMarathon": 8061, "timeMarathon": 18636},
         {"userId": 1, "calendarDate": "2026-12-02", "time5K": 1545, "time10K": 3393,
          "timeHalfMarathon": 8134, "timeMarathon": 18946}]
READY = [{"calendarDate": "2026-12-02", "level": "MODERATE", "feedbackShort": "RECOVERY_IN_PROGRESS",
          "recoveryTime": 1169, "score": 63, "timestamp": "2026-12-02T19:07:54.0",
          "sleepScoreFactorPercent": 0, "hrvFactorPercent": 0, "stressHistoryFactorPercent": 0,
          "acwrFactorPercent": 84, "recoveryTimeFactorPercent": 69},
         {"calendarDate": "2026-12-02", "level": "HIGH", "feedbackShort": "WELL_RECOVERED",
          "recoveryTime": 227, "score": 75, "timestamp": "2026-12-02T03:00:00.0"}]
STATUS = {"calendarDate": "2026-12-02",
          "mostRecentTrainingLoadBalance": {"metricsTrainingLoadBalanceDTOMap": {"99": {
              "monthlyLoadAerobicLow": 933.4, "monthlyLoadAerobicLowTargetMin": 193, "monthlyLoadAerobicLowTargetMax": 369,
              "monthlyLoadAerobicHigh": 0.0, "monthlyLoadAerobicHighTargetMin": 299, "monthlyLoadAerobicHighTargetMax": 475,
              "monthlyLoadAnaerobic": 18.7, "monthlyLoadAnaerobicTargetMin": 0, "monthlyLoadAnaerobicTargetMax": 176,
              "trainingBalanceFeedbackPhrase": "AEROBIC_HIGH_SHORTAGE"}}},
          "mostRecentTrainingStatus": {"latestTrainingStatusData": {"99": {"acuteTrainingLoadDTO": {
              "dailyAcuteChronicWorkloadRatio": 1.1, "acwrStatus": "OPTIMAL"}}}}}


class TestParsers:
    def test_race_predictions_per_day(self):
        rows = G.race_predictions(RACES)
        assert rows[1] == {"day": "2026-12-02", "race_5k_s": 1545.0, "race_10k_s": 3393.0,
                           "race_half_s": 8134.0, "race_marathon_s": 18946.0}
        assert G.race_predictions(None) == [] and G.race_predictions([{"x": 1}]) == []

    def test_readiness_takes_the_newest_entry_of_the_day(self):
        r = G.readiness(READY)
        assert r["readiness_level"] == "MODERATE" and r["recovery_time_min"] == 1169.0
        assert r["readiness_acwr_pct"] == 84.0
        assert G.readiness([]) is None and G.readiness({}) is None

    def test_load_balance_and_ratio_from_under_a_device_id(self):
        s = G.training_status(STATUS)
        assert s["load_aero_high"] == 0.0 and s["load_aero_high_min"] == 299.0
        assert s["balance_feedback"] == "AEROBIC_HIGH_SHORTAGE" and s["acwr"] == 1.1 and s["acwr_status"] == "OPTIMAL"
        assert G.training_status({"calendarDate": "2026-12-02"}) is None

    def test_single_readings(self):
        assert G.endurance({"overallScore": 4691, "classification": 1, "calendarDate": "2026-12-02"}) == {
            "day": "2026-12-02", "endurance_score": 4691, "endurance_class": 1}
        assert G.endurance({"overallScore": None, "calendarDate": "2026-12-02"}) is None
        assert G.tolerance([{"calendarDate": "2026-11-05", "totalImpactLoad": 1, "tolerance": 2},
                            {"calendarDate": "2026-12-02", "totalImpactLoad": 13872, "tolerance": 20351}]) == {
            "day": "2026-12-02", "impact_load": 13872.0, "tolerance_load": 20351.0}
        assert G.fitness_age({"fitnessAge": 34.54598, "lastUpdated": "2026-12-02T00:00:00.0"}) == {
            "day": "2026-12-02", "fitness_age": 34.5}
        assert G.heat([{"heatAltitudeAcclimation": {"calendarDate": "2026-12-02", "heatAcclimationPercentage": 34}}]) == {
            "day": "2026-12-02", "heat_accl_pct": 34.0}
        # as Garmin sends them: lists of partial entries, one misspelling the heart-rate key
        lactate = [{"hearRate": None, "speed": 0.3}, {"hearRate": 163, "speed": None}]
        power = [{"functionalThresholdPower": 414, "sport": "RUNNING"}]
        assert G.threshold(lactate, power, "2026-12-02") == {"day": "2026-12-02", "lthr_bpm": 163.0, "ftp_run_w": 414.0}
        assert G.threshold([{"heartRate": 160}], None, "2026-12-02") == {"day": "2026-12-02", "lthr_bpm": 160.0}
        assert G.threshold({}, None, "2026-12-02") is None and G.threshold(None, [], "2026-12-02") is None


def _fetch(path):
    if "racepredictions/daily/me" in path:
        return RACES
    if "endurancescore" in path:
        return {"overallScore": 4691, "classification": 1, "calendarDate": "2026-12-02"}
    if "fitnessage" in path:
        raise RuntimeError("this watch has none")
    return None


class TestRefresh:
    def test_each_score_is_asked_alone_and_a_failure_loses_nothing(self, store):
        out = G.refresh(store, _fetch, "me", date(2026, 12, 2))
        assert out["race_days"] == 2 and out["scores"] == 1
        row = store.query("SELECT * FROM garmin_scores WHERE day = '2026-12-02'")[0]
        assert row["race_half_s"] == 8134.0 and row["endurance_score"] == 4691 and row["fitness_age"] is None
        assert store.scalar("SELECT COUNT(*) FROM raw_documents WHERE endpoint LIKE 'garmin_score:%'") >= 5

    def test_a_second_refresh_does_not_duplicate(self, store):
        G.refresh(store, _fetch, "me", date(2026, 12, 2))
        G.refresh(store, _fetch, "me", date(2026, 12, 2))
        assert store.scalar("SELECT COUNT(*) FROM garmin_scores") == 2

    def test_the_race_window_is_at_most_a_year(self, store):
        paths = []
        G.refresh(store, lambda p: paths.append(p), "me", date(2026, 12, 2), races_since=date(2020, 1, 1))
        assert "fromCalendarDate=2025-12-07" in paths[0]

    def test_archive_rebuild_needs_no_request(self, store):
        store.store_raw("connect", "training_readiness", "2026-12-02", READY)
        store.store_raw("connect", "training_readiness", "2026-11-01", [])
        store.store_raw("connect", "training_status", "2026-12-02", STATUS)
        store.conn.commit()
        assert G.from_archive(store) == {"readiness": 1, "training_status": 1, "sleep_need": 0,
                                           "battery_events": 0, "battery_verdicts": 0}
        row = store.query("SELECT * FROM garmin_scores")[0]
        assert row["readiness_level"] == "MODERATE" and row["load_aero_low_max"] == 369.0


class TestView:
    def test_empty_database_says_so(self, store):
        v = GV.garmin_view(store, date(2026, 12, 2))
        assert v["has_data"] is False and v["races"] == [] and v["latest"] == {}

    def test_latest_is_per_measure_with_its_day(self, store):
        G.refresh(store, _fetch, "me", date(2026, 12, 2))
        store.upsert("garmin_scores", ["day"], {"day": "2026-12-03", "ftp_run_w": 400.0})
        store.conn.commit()
        v = GV.garmin_view(store, date(2026, 12, 3))
        assert v["latest"]["endurance_score"] == {"value": 4691.0, "day": "2026-12-02"}
        assert v["latest"]["ftp_run_w"] == {"value": 400.0, "day": "2026-12-03"}
        half = next(r for r in v["races"] if r["label"] == "Half marathon")
        assert (half["garmin_s"], half["garmin_first_s"]) == (8134.0, 8061.0)
        assert half["garmin_first_day"] == "2026-09-01" and half["your_best_s"] is None

    def test_the_route(self, settings, store):
        G.refresh(store, _fetch, "me", date(2026, 12, 2))
        body = TestClient(create_app(settings)).get("/api/garmin-scores").json()
        assert body["has_data"] is True and body["races"][0]["label"] == "5 k"
        assert body["first_day"] == "2026-09-01"


class TestAssistant:
    def test_says_so_without_data(self, store):
        from odeda.assistant import body_tools as B

        out = B.garmin_scores(store, {})
        assert out["has_data"] is False and "Sync" in out["note"]

    def test_reports_both_views_and_the_caveat(self, store):
        from odeda.assistant import body_tools as B

        G.refresh(store, _fetch, "me", date(2026, 12, 2))
        out = B.garmin_scores(store, {})
        half = next(r for r in out["race_predictions"] if r["label"] == "Half marathon")
        assert half["garmin"] == "2:15:34" and half["garmin_first"] == "2:14:21"
        assert "can be far faster" in out["note"] and json.dumps(out)


SLEEP = {"dailySleepDTO": {"calendarDate": "2026-12-02", "sleepTimeSeconds": 24480,
                           "nextSleepNeed": {"actual": 470, "baseline": 470, "feedback": "NO_CHANGE_NO_ADJUSTMENTS",
                                             "recommendedBedtimeStartMins": 1250, "recommendedBedtimeEndMins": 1270},
                           "sleepAlignment": {"status": "ONBOARDING", "optimalSleepWindowStartMins": None}}}
WELLNESS = {"bodyBatteryActivityEventList": [
    {"activityId": 25271534462, "activityName": "Doha Running", "eventType": "ACTIVITY", "bodyBatteryImpact": -8,
     "durationInMilliseconds": 3240000, "eventStartTimeGmt": "2026-12-02T18:12:39", "shortFeedback": "IMPROVING_AEROBIC_BASE"}],
    "bodyBatteryDynamicFeedbackEvent": {"bodyBatteryLevel": "LOW", "feedbackShortType": "SLEEP_PREPARATION"}}


class TestSleepAndBattery:
    def test_parsers(self):
        r = G.sleep_need(SLEEP)
        assert r["day"] == "2026-12-02" and r["sleep_need_min"] == 470.0 and r["bedtime_from_min"] == 1250.0
        assert r["sleep_window_status"] == "ONBOARDING"
        assert G.sleep_need({"dailySleepDTO": {"calendarDate": "2026-12-01"}}) is None and G.sleep_need(None) is None
        events, verdict = G.battery_events(WELLNESS, "2026-12-02")
        assert events[0]["impact"] == -8.0 and events[0]["duration_s"] == 3240.0 and events[0]["activity_id"] == "25271534462"
        assert verdict == {"day": "2026-12-02", "bb_level": "LOW", "bb_feedback": "SLEEP_PREPARATION"}
        assert G.battery_events({}, "d") == ([], None)

    def test_archive_rebuild_and_view(self, store):
        store.store_raw("connect", "sleep", "2026-12-02", SLEEP)
        store.store_raw("connect", "wellness", "2026-12-02", WELLNESS)
        store.upsert("sleep", ["day"], {"day": "2026-12-02", "total_sleep_s": 24480})
        store.conn.commit()
        out = G.from_archive(store)
        assert out["sleep_need"] == 1 and out["battery_events"] == 1 and out["battery_verdicts"] == 1
        G.from_archive(store)  # idempotent
        assert store.scalar("SELECT COUNT(*) FROM body_battery_events") == 1
        v = GV.garmin_view(store, date(2026, 12, 3))
        assert v["sleep"]["need_min"] == 470.0 and v["sleep"]["slept_min"] == 408
        assert v["battery"]["events"][0]["impact"] == -8.0 and v["battery"]["verdict"]["bb_level"] == "LOW"
