"""Run and walk stretches, as Garmin's own run/walk detection labels them.

Garmin Connect splits a run into stretches typed `RWD_RUN`, `RWD_WALK` and `RWD_STAND`
(its run/walk detection, worked out from the recording, so it needs no structured workout
and exists for runs from every watch, old ones included). `/typedsplits` lists them with
each stretch's length, pace and heart rate. That is what answers "did I keep to my 4 and 1"
for a run with no workout on the watch, and it is the reason this is fetched for every run
rather than only the recent ones.

Raw-first like the laps: the payload is archived, even when empty so it is not asked twice,
and `reparse` rebuilds the table from the archive without a request.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

ENDPOINT = "activity_typed_splits"
PATH = "/activity-service/activity/{activity_id}/typedsplits"
KEPT = ("RWD_RUN", "RWD_WALK", "RWD_STAND")
RUN_TYPES = ("running", "treadmill_running", "trail_running")


def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if f != f else f


def _gmt(stamp: Any) -> datetime | None:
    if not stamp:
        return None
    try:
        return datetime.fromisoformat(str(stamp).replace("Z", "")).replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def normalize(payload: Any, activity_id: str, start_utc: str | None) -> list[dict[str, Any]]:
    """`activity_run_walk` rows from a typed-splits payload, in order of start."""
    if not isinstance(payload, dict):
        return []
    t0 = _gmt(start_utc)
    rows = []
    for s in payload.get("splits") or []:
        if not isinstance(s, dict) or s.get("type") not in KEPT:
            continue
        started = _gmt(s.get("startTimeGMT"))
        rows.append({
            "activity_id": activity_id,
            "split_type": str(s["type"]),
            "start_offset_s": round((started - t0).total_seconds(), 1) if started and t0 else None,
            "duration_s": _num(s.get("duration")),
            "distance_m": _num(s.get("distance")),
            "avg_speed_mps": _num(s.get("averageSpeed")),
            "avg_hr": _num(s.get("averageHR")),
            "avg_cadence_spm": _num(s.get("averageRunCadence")),
            "avg_power_w": _num(s.get("averagePower")),
        })
    rows.sort(key=lambda r: (r["start_offset_s"] is None, r["start_offset_s"] or 0.0))
    for i, r in enumerate(rows, 1):
        r["split_index"] = i
    return rows


def store_rows(store, activity_id: str, rows: Iterable[dict[str, Any]]) -> int:
    rows = list(rows)
    with store.tx() as conn:
        conn.execute("DELETE FROM activity_run_walk WHERE activity_id = ?", (activity_id,))
        conn.executemany(
            "INSERT INTO activity_run_walk (activity_id, split_index, split_type, start_offset_s, "
            "duration_s, distance_m, avg_speed_mps, avg_hr, avg_cadence_spm, avg_power_w) VALUES "
            "(:activity_id, :split_index, :split_type, :start_offset_s, :duration_s, :distance_m, "
            ":avg_speed_mps, :avg_hr, :avg_cadence_spm, :avg_power_w)",
            rows,
        )
    return len(rows)


def sync_activity(store, activity_id: str, fetcher: Callable[[str], Any]) -> dict[str, Any]:
    payload = fetcher(PATH.format(activity_id=activity_id))
    store.store_raw("connect", ENDPOINT, activity_id, payload if payload is not None else {})
    start = store.scalar("SELECT start_time_utc FROM activities WHERE activity_id = ?", (activity_id,))
    return {"activity_id": activity_id,
            "stretches": store_rows(store, activity_id, normalize(payload, activity_id, start))}


def activities_missing(store, limit: int | None = None) -> list[str]:
    """Runs never asked about, newest first."""
    marks = ",".join("?" for _ in RUN_TYPES)
    sql = (
        f"SELECT a.activity_id FROM activities a WHERE a.activity_type IN ({marks}) "
        "AND NOT EXISTS (SELECT 1 FROM raw_documents r WHERE r.endpoint = ? AND r.ref_key = a.activity_id) "
        "ORDER BY a.start_time_utc DESC, a.activity_id DESC"
    )
    if limit:
        sql += f" LIMIT {int(limit)}"
    return [r["activity_id"] for r in store.query(sql, (*RUN_TYPES, ENDPOINT))]


def reparse(store) -> int:
    """Rebuild every activity's stretches from the archive. No request."""
    n = 0
    for r in store.query("SELECT ref_key, payload FROM raw_documents WHERE endpoint = ?", (ENDPOINT,)):
        if not store.scalar("SELECT 1 FROM activities WHERE activity_id = ?", (r["ref_key"],)):
            continue
        start = store.scalar("SELECT start_time_utc FROM activities WHERE activity_id = ?", (r["ref_key"],))
        store_rows(store, r["ref_key"], normalize(json.loads(r["payload"]), r["ref_key"], start))
        n += 1
    return n
