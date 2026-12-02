"""Time in heart-rate zones for an activity, fetched on its own.

`connect.sync_activities` fetches these while it pages the activity list, but the Sync
button's backfill walk does not, and neither runs for an activity the list already held.
So an activity could be stored for months with no zones, and the training load computed
from average heart rate instead of from the time spent in each zone. This is the same
queue-from-the-database shape as the laps: ask for what is missing, newest first, and
archive even an empty answer so it is not asked for twice.
"""

from __future__ import annotations

from typing import Any, Callable

from . import normalize as norm

ENDPOINT = "activity_hr_zones"
ZONES_PATH = "/activity-service/activity/{activity_id}/hrTimeInZones"


def activities_missing_zones(store, limit: int | None = None) -> list[str]:
    """Activities whose zones were never asked for. Newest first."""
    sql = (
        "SELECT a.activity_id FROM activities a "
        "WHERE NOT EXISTS (SELECT 1 FROM raw_documents r "
        "                  WHERE r.endpoint = ? AND r.ref_key = a.activity_id) "
        "ORDER BY a.start_time_utc DESC, a.activity_id DESC"
    )
    if limit:
        sql += f" LIMIT {int(limit)}"
    return [r["activity_id"] for r in store.query(sql, (ENDPOINT,))]


def sync_activity_zones(store, activity_id: str, fetcher: Callable[[str], Any]) -> dict[str, Any]:
    """Fetch, archive and store one activity's zones, and re-derive its training load."""
    payload = fetcher(ZONES_PATH.format(activity_id=activity_id))
    store.store_raw("connect", ENDPOINT, activity_id, payload if payload is not None else [])
    zones = norm.normalize_hr_zones(payload)
    if not zones:
        return {"activity_id": activity_id, "zones": 0}
    from ..analytics import load as load_mod

    row = store.query(
        "SELECT activity_id, avg_hr, moving_time_s, duration_s FROM activities WHERE activity_id = ?",
        (activity_id,),
    )
    with store.tx() as conn:
        conn.execute("DELETE FROM activity_hr_zones WHERE activity_id = ?", (activity_id,))
        conn.executemany(
            "INSERT INTO activity_hr_zones (activity_id, zone, seconds) VALUES (?, ?, ?)",
            [(activity_id, z, s) for z, s in zones.items()],
        )
        if row:
            conn.execute(
                "UPDATE activities SET trimp = ? WHERE activity_id = ?",
                (load_mod.activity_trimp(dict(row[0]), zones, store.settings), activity_id),
            )
    return {"activity_id": activity_id, "zones": len(zones)}
