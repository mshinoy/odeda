"""Garmin's own scores, kept beside Odeda's so the two can be compared.

Odeda works out its own readiness, training load and race projection. Garmin works out
its own, and since the Fenix 8 it offers more (an endurance score, running tolerance, a
load balance with targets, the readiness factors, a running threshold power). They are
stored in one row per day, `garmin_scores`, never mixed into Odeda's tables: a number
here is what Garmin said, whether or not Odeda agrees.

Two sources feed it. Some come from documents the sync already archives (the readiness
and training-status documents of every day), and `from_archive` rebuilds those with no
request. The rest are asked for: Garmin's race predictions for each day of the last year
in one request, and today's endurance score, running tolerance, fitness age, heat
acclimation and threshold. Each is fetched on its own, so one missing on this watch never
loses the others, and each answer is archived before it is read.
"""

from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from typing import Any, Callable, Mapping

from . import normalize as norm

log = logging.getLogger(__name__)

TABLE = "garmin_scores"

#: Garmin keeps race predictions per day; one request may span at most a year.
RACE_WINDOW_DAYS = 360


def _f(v: Any) -> float | None:
    return norm.as_float(v)


def race_predictions(payload: Any) -> list[dict[str, Any]]:
    """`/racepredictions/daily/{user}` -> one row per day. Times are seconds."""
    rows = []
    for e in payload if isinstance(payload, list) else []:
        if not isinstance(e, Mapping) or not e.get("calendarDate"):
            continue
        rows.append({
            "day": str(e["calendarDate"])[:10], "race_5k_s": _f(e.get("time5K")),
            "race_10k_s": _f(e.get("time10K")), "race_half_s": _f(e.get("timeHalfMarathon")),
            "race_marathon_s": _f(e.get("timeMarathon")),
        })
    return rows


def endurance(payload: Any) -> dict[str, Any] | None:
    if not isinstance(payload, Mapping) or payload.get("overallScore") is None or not payload.get("calendarDate"):
        return None
    return {"day": str(payload["calendarDate"])[:10], "endurance_score": norm.as_int(payload["overallScore"]),
            "endurance_class": norm.as_int(payload.get("classification"))}


def tolerance(payload: Any) -> dict[str, Any] | None:
    """The latest week of `/runningtolerance/stats`."""
    rows = [e for e in payload if isinstance(e, Mapping) and e.get("calendarDate")] if isinstance(payload, list) else []
    if not rows:
        return None
    e = max(rows, key=lambda r: str(r["calendarDate"]))
    return {"day": str(e["calendarDate"])[:10], "impact_load": _f(e.get("totalImpactLoad")),
            "tolerance_load": _f(e.get("tolerance"))}


def fitness_age(payload: Any) -> dict[str, Any] | None:
    if not isinstance(payload, Mapping) or payload.get("fitnessAge") is None:
        return None
    day = str(payload.get("lastUpdated") or "")[:10]
    return {"day": day, "fitness_age": round(float(payload["fitnessAge"]), 1)} if day else None


def heat(payload: Any) -> dict[str, Any] | None:
    e = payload[0] if isinstance(payload, list) and payload else None
    if not isinstance(e, Mapping):
        return None
    h = e.get("heatAltitudeAcclimation") or {}
    day = str(h.get("calendarDate") or "")[:10]
    pct = _f(h.get("heatAcclimationPercentage"))
    return {"day": day, "heat_accl_pct": pct} if day and pct is not None else None


def _entries(payload: Any) -> list[Mapping[str, Any]]:
    if isinstance(payload, Mapping):
        return [payload]
    return [e for e in payload if isinstance(e, Mapping)] if isinstance(payload, list) else []


def threshold(lactate: Any, power: Any, today: str) -> dict[str, Any] | None:
    """Heart rate at the lactate threshold, and running functional threshold power.

    Both come back as lists of partial entries (one carries the speed, another the heart
    rate), and Garmin spells the heart-rate key `hearRate` in one of its documents.
    """
    row: dict[str, Any] = {}
    for e in _entries(lactate):
        hr = _f(e.get("heartRate") or e.get("hearRate"))
        if hr:
            row["lthr_bpm"] = hr
    for e in _entries(power):
        w = _f(e.get("functionalThresholdPower"))
        if w:
            row["ftp_run_w"] = w
    return {"day": today, **row} if row else None


def readiness(payload: Any) -> dict[str, Any] | None:
    """The newest entry of a day's `/trainingreadiness`, with Garmin's factors."""
    rows = [e for e in payload if isinstance(e, Mapping) and e.get("calendarDate")] if isinstance(payload, list) else []
    if not rows:
        return None
    e = max(rows, key=lambda r: str(r.get("timestamp") or ""))
    return {
        "day": str(e["calendarDate"])[:10], "readiness_level": e.get("level"),
        "readiness_feedback": e.get("feedbackShort"), "recovery_time_min": _f(e.get("recoveryTime")),
        "readiness_sleep_pct": _f(e.get("sleepScoreFactorPercent")),
        "readiness_hrv_pct": _f(e.get("hrvFactorPercent")),
        "readiness_stress_pct": _f(e.get("stressHistoryFactorPercent")),
        "readiness_acwr_pct": _f(e.get("acwrFactorPercent")),
        "readiness_recovery_pct": _f(e.get("recoveryTimeFactorPercent")),
    }


_BALANCE = (("aero_low", "AerobicLow"), ("aero_high", "AerobicHigh"), ("anaerobic", "Anaerobic"))


def training_status(payload: Any) -> dict[str, Any] | None:
    """Load balance against its targets, and the acute:chronic ratio, from the day's
    `/trainingstatus/aggregated` (both sit under a device id)."""
    if not isinstance(payload, Mapping):
        return None
    day = str(payload.get("calendarDate") or "")[:10]
    row: dict[str, Any] = {}
    bal = ((payload.get("mostRecentTrainingLoadBalance") or {}).get("metricsTrainingLoadBalanceDTOMap") or {})
    b = next(iter(bal.values()), None) if isinstance(bal, Mapping) else None
    if isinstance(b, Mapping):
        day = day or str(b.get("calendarDate") or "")[:10]
        for col, key in _BALANCE:
            row[f"load_{col}"] = _f(b.get(f"monthlyLoad{key}"))
            row[f"load_{col}_min"] = _f(b.get(f"monthlyLoad{key}TargetMin"))
            row[f"load_{col}_max"] = _f(b.get(f"monthlyLoad{key}TargetMax"))
        row["balance_feedback"] = b.get("trainingBalanceFeedbackPhrase")
    data = ((payload.get("mostRecentTrainingStatus") or {}).get("latestTrainingStatusData") or {})
    d = next(iter(data.values()), None) if isinstance(data, Mapping) else None
    if isinstance(d, Mapping):
        a = d.get("acuteTrainingLoadDTO") or {}
        day = day or str(d.get("calendarDate") or "")[:10]
        row["acwr"] = _f(a.get("dailyAcuteChronicWorkloadRatio"))
        row["acwr_status"] = a.get("acwrStatus")
    return {"day": day, **row} if day and row else None


def sleep_need(payload: Any) -> dict[str, Any] | None:
    """Sleep need and bedtime window, from a night's `/dailySleepData` document.

    `nextSleepNeed` is for the night to come; `sleepAlignment` says whether Garmin has
    learned the athlete's best window yet (it says ONBOARDING for the first weeks).
    """
    d = (payload or {}).get("dailySleepDTO") if isinstance(payload, Mapping) else None
    if not isinstance(d, Mapping):
        return None
    need = d.get("nextSleepNeed") if isinstance(d.get("nextSleepNeed"), Mapping) else None
    align = d.get("sleepAlignment") if isinstance(d.get("sleepAlignment"), Mapping) else None
    day = str(d.get("calendarDate") or "")[:10]
    if not day or not (need or align):
        return None
    row: dict[str, Any] = {"day": day}
    if need:
        row.update(sleep_need_min=_f(need.get("actual")), sleep_baseline_min=_f(need.get("baseline")),
                   sleep_need_feedback=need.get("feedback"),
                   bedtime_from_min=_f(need.get("recommendedBedtimeStartMins")),
                   bedtime_to_min=_f(need.get("recommendedBedtimeEndMins")))
    if align:
        row["sleep_window_status"] = align.get("status")
    return row


def battery_events(payload: Any, day: str) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """The events Garmin lists as moving Body Battery for the day, and its end-of-day verdict
    (from a day's `/usersummary` document)."""
    if not isinstance(payload, Mapping):
        return [], None
    rows = []
    for e in payload.get("bodyBatteryActivityEventList") or []:
        if not isinstance(e, Mapping) or not e.get("eventStartTimeGmt"):
            continue
        ms = _f(e.get("durationInMilliseconds"))
        rows.append({
            "day": day, "event_start_utc": str(e["eventStartTimeGmt"]), "event_type": str(e.get("eventType") or "EVENT"),
            "activity_id": None if e.get("activityId") is None else str(e["activityId"]),
            "activity_name": e.get("activityName"), "impact": _f(e.get("bodyBatteryImpact")),
            "duration_s": None if ms is None else ms / 1000.0, "feedback": e.get("shortFeedback"),
        })
    fb = payload.get("bodyBatteryDynamicFeedbackEvent")
    verdict = None
    if isinstance(fb, Mapping) and (fb.get("bodyBatteryLevel") or fb.get("feedbackShortType")):
        verdict = {"day": day, "bb_level": fb.get("bodyBatteryLevel"), "bb_feedback": fb.get("feedbackShortType")}
    return rows, verdict


def store_row(store, row: dict[str, Any] | None) -> bool:
    if not row or not row.get("day"):
        return False
    store.upsert(TABLE, ["day"], {k: v for k, v in row.items()})
    return True


def from_archive(store) -> dict[str, int]:
    """Rebuild what the archived readiness and training-status documents hold. No request."""
    n = {"readiness": 0, "training_status": 0, "sleep_need": 0, "battery_events": 0, "battery_verdicts": 0}
    for r in store.query("SELECT payload FROM raw_documents WHERE endpoint = 'training_readiness' ORDER BY id"):
        if r["payload"] in ("[]", "{}", "null"):
            continue
        n["readiness"] += store_row(store, readiness(json.loads(r["payload"])))
    for r in store.query(
        "SELECT payload FROM raw_documents WHERE endpoint = 'training_status' "
        "AND payload LIKE '%metricsTrainingLoadBalanceDTOMap%' ORDER BY id"
    ):
        n["training_status"] += store_row(store, training_status(json.loads(r["payload"])))
    for r in store.query(
        "SELECT payload FROM raw_documents WHERE endpoint = 'sleep' AND payload LIKE '%nextSleepNeed%' "
        "OR endpoint = 'sleep' AND payload LIKE '%sleepAlignment%' ORDER BY id"
    ):
        n["sleep_need"] += store_row(store, sleep_need(json.loads(r["payload"])))
    for r in store.query(
        "SELECT ref_key, payload FROM raw_documents WHERE endpoint = 'wellness' "
        "AND payload LIKE '%bodyBatteryActivityEventList%' ORDER BY id"
    ):
        events, verdict = battery_events(json.loads(r["payload"]), r["ref_key"])
        for e in events:
            store.upsert("body_battery_events", ["day", "event_start_utc", "event_type"], e)
            n["battery_events"] += 1
        n["battery_verdicts"] += store_row(store, verdict)
    store.conn.commit()
    return n


def _ask(store, name: str, day: str, path: str, fetcher: Callable[[str], Any]) -> Any:
    """One request, archived whatever it says, never raising: a missing score is not a failure."""
    try:
        payload = fetcher(path)
    except Exception as exc:  # noqa: BLE001 - a score this watch does not have must not stop the rest
        log.warning("garmin score %s failed: %s", name, exc)
        return None
    store.store_raw("connect", f"garmin_score:{name}", day, payload if payload is not None else {})
    return payload


def refresh(store, fetcher: Callable[[str], Any], user: str, today: date | None = None,
            races_since: date | None = None) -> dict[str, int]:
    """Ask Garmin for its scores. Race predictions for `races_since`..today (default: the
    last year, one request), everything else for today."""
    today = today or date.today()
    d = today.isoformat()
    out = {"race_days": 0, "scores": 0}
    start = max(races_since or (today - timedelta(days=RACE_WINDOW_DAYS)), today - timedelta(days=RACE_WINDOW_DAYS))
    payload = _ask(store, "race_predictions", d,
                   f"/metrics-service/metrics/racepredictions/daily/{user}?fromCalendarDate={start}&toCalendarDate={d}", fetcher)
    for row in race_predictions(payload):
        out["race_days"] += store_row(store, row)
    week = (today - timedelta(days=28)).isoformat()
    for name, path, fn in (
        ("endurance", f"/metrics-service/metrics/endurancescore?calendarDate={d}", endurance),
        ("tolerance", f"/metrics-service/metrics/runningtolerance/stats?startDate={week}&endDate={d}&aggregation=weekly", tolerance),
        ("fitness_age", f"/fitnessage-service/fitnessage/{d}", fitness_age),
        ("heat", f"/metrics-service/metrics/maxmet/daily/{d}/{d}", heat),
    ):
        out["scores"] += store_row(store, fn(_ask(store, name, d, path, fetcher)))
    lactate = _ask(store, "threshold", d, "/biometric-service/biometric/latestLactateThreshold", fetcher)
    power = _ask(store, "power_threshold", d, f"/biometric-service/biometric/powerToWeight/latest/{d}?sport=Running", fetcher)
    out["scores"] += store_row(store, threshold(lactate, power, d))
    out.update(from_archive(store))
    store.conn.commit()
    return out
