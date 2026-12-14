"""Garmin's own scores next to Odeda's own, for one page.

Everything here is read from `garmin_scores` (what Garmin said) and from Odeda's own
analytics (what Odeda works out), side by side. Neither is called right: the page says
where they disagree and leaves it there. "Latest" is per measure, because Garmin gives
different scores on different days, and says which day each came from.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from ..ingest import hr_zone_settings as zset
from . import performance as perf
from . import readiness as ready

#: Columns that are a single reading, with the day it came from.
_LATEST = (
    "endurance_score", "endurance_class", "ftp_run_w", "lthr_bpm", "heat_accl_pct", "fitness_age",
    "impact_load", "tolerance_load", "acwr", "acwr_status", "balance_feedback",
)
_BLOCKS = {
    "readiness": ("readiness_level", "readiness_feedback", "recovery_time_min", "readiness_sleep_pct",
                  "readiness_hrv_pct", "readiness_stress_pct", "readiness_acwr_pct", "readiness_recovery_pct"),
    "load_balance": ("load_aero_low", "load_aero_low_min", "load_aero_low_max", "load_aero_high",
                     "load_aero_high_min", "load_aero_high_max", "load_anaerobic", "load_anaerobic_min",
                     "load_anaerobic_max"),
}
_RACES = (("5 k", 5000.0, "race_5k_s"), ("10 k", 10000.0, "race_10k_s"),
          ("Half marathon", 21097.5, "race_half_s"), ("Marathon", 42195.0, "race_marathon_s"))


def _latest(store, columns) -> dict[str, Any]:
    """The newest non-null value of each column, and its day."""
    out: dict[str, Any] = {}
    for c in columns:
        r = store.query(f"SELECT day, {c} AS v FROM garmin_scores WHERE {c} IS NOT NULL ORDER BY day DESC LIMIT 1")
        if r:
            out[c] = {"value": r[0]["v"], "day": r[0]["day"]}
    return out


def _block(store, columns) -> dict[str, Any] | None:
    """The newest row that has any of the columns, as that row's values."""
    cond = " OR ".join(f"{c} IS NOT NULL" for c in columns)
    r = store.query(f"SELECT day, {', '.join(columns)} FROM garmin_scores WHERE {cond} ORDER BY day DESC LIMIT 1")
    return dict(r[0]) if r else None


def garmin_view(store, today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    n = store.scalar("SELECT COUNT(*) FROM garmin_scores") or 0
    out: dict[str, Any] = {"has_data": bool(n), "latest": _latest(store, _LATEST)}
    for name, cols in _BLOCKS.items():
        out[name] = _block(store, cols)
    # Race predictions: the newest of each, the same distance a year back, and Odeda's own.
    year = (today - timedelta(days=365)).isoformat()
    bests = {b["distance_m"]: b for b in perf.personal_bests(store, since_day=year)}
    races = []
    for label, metres, col in _RACES:
        now = store.query(f"SELECT day, {col} AS v FROM garmin_scores WHERE {col} IS NOT NULL ORDER BY day DESC LIMIT 1")
        then = store.query(f"SELECT day, {col} AS v FROM garmin_scores WHERE {col} IS NOT NULL ORDER BY day LIMIT 1")
        if not now:
            continue
        b = bests.get(metres)
        races.append({
            "label": label, "distance_m": metres, "garmin_s": now[0]["v"], "garmin_day": now[0]["day"],
            "garmin_first_s": then[0]["v"], "garmin_first_day": then[0]["day"],
            "your_best_s": None if b is None else float(b["seconds"]),
            "your_best_day": None if b is None else b.get("day"),
        })
    out["races"] = races
    try:
        race = ready.compute_race(store, today)
    except Exception:  # noqa: BLE001 - a missing calendar must not hide Garmin's numbers
        race = {"projection": None}
    proj = race.get("projection")
    out["odeda_projection"] = None if not proj else {
        "distance_m": race.get("race", {}).get("distance_m") if race.get("race") else None,
        "seconds": proj["projected_seconds"], "from_label": proj["from_label"], "from_day": proj["from_day"],
    }
    try:
        r = ready.compute_readiness(store)
        out["odeda_readiness"] = {"day": r.get("day"), "score": r.get("score"), "band": r.get("band")}
    except Exception:  # noqa: BLE001
        out["odeda_readiness"] = None
    # Sleep: how long Garmin says tonight should be, against what the last recorded night was.
    need = store.query(
        "SELECT day, sleep_need_min, sleep_baseline_min, sleep_need_feedback, bedtime_from_min, "
        "bedtime_to_min, sleep_window_status FROM garmin_scores WHERE sleep_need_min IS NOT NULL "
        "ORDER BY day DESC LIMIT 1")
    out["sleep"] = None
    if need:
        n0 = need[0]
        slept = store.scalar("SELECT total_sleep_s FROM sleep WHERE day = ?", (n0["day"],))
        out["sleep"] = {
            "night_day": n0["day"], "need_min": n0["sleep_need_min"], "baseline_min": n0["sleep_baseline_min"],
            "feedback": n0["sleep_need_feedback"], "bedtime_from_min": n0["bedtime_from_min"],
            "bedtime_to_min": n0["bedtime_to_min"], "window_status": n0["sleep_window_status"],
            "slept_min": None if slept is None else round(float(slept) / 60.0),
        }
    verdict = store.query(
        "SELECT day, bb_level, bb_feedback FROM garmin_scores WHERE bb_level IS NOT NULL ORDER BY day DESC LIMIT 1")
    out["battery"] = {
        "verdict": dict(verdict[0]) if verdict else None,
        "events": [dict(r) for r in store.query(
            "SELECT day, activity_id, activity_name, impact, duration_s, feedback FROM body_battery_events "
            "ORDER BY day DESC, event_start_utc DESC LIMIT 10")],
    }
    first = store.query("SELECT MIN(day) AS d FROM garmin_scores")
    out["first_day"] = first[0]["d"] if first and first[0]["d"] else None
    return out


def hr_zones_view(store) -> dict[str, Any]:
    """Garmin's zone setup now and every setup it has had, oldest first. Each past setup says
    which way the threshold and the zone floors moved against the one before it."""
    history = zset.history(store)
    rows = []
    for i, h in enumerate(history):
        prev = history[i - 1] if i else None
        rows.append({**h, "lthr_change": None if prev is None or h["lthr_bpm"] is None or prev["lthr_bpm"] is None
                     else h["lthr_bpm"] - prev["lthr_bpm"]})
    return {"current": rows[-1] if rows else None, "history": rows}


def setup_for_activity(store, day: str | None) -> dict[str, Any] | None:
    """The zone setup that applied to an activity on `day`. `assumed` is true when the day is
    before the oldest row Odeda holds, so the oldest row is only presumed to have held."""
    history = zset.history(store)
    s = zset.setup_for(history, day) if day else None
    if s is None:
        return None
    return {**s, "assumed": bool(day and day < min(h["since_day"] for h in history))}
