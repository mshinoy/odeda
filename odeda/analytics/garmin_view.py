"""Garmin's own scores next to Odeda's own, for one page.

Everything here is read from `garmin_scores` (what Garmin said) and from Odeda's own
analytics (what Odeda works out), side by side. Neither is called right: the page says
where they disagree and leaves it there. "Latest" is per measure, because Garmin gives
different scores on different days, and says which day each came from.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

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
    first = store.query("SELECT MIN(day) AS d FROM garmin_scores")
    out["first_day"] = first[0]["d"] if first and first[0]["d"] else None
    return out
