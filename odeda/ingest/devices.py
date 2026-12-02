"""Which watch recorded what.

A watch change shifts some measures (wrist heart rate, VO2max, Garmin's load figures), so a
trend that crosses one should say so. Garmin names the watch on every activity (`deviceId`
in the list entry, already archived), and `/device-service/deviceregistration/devices` gives
the registered watches their names. Both are stored apart from the activity tables:
`activity_devices` (which watch recorded each activity) and `devices` (what each is called).
"""

from __future__ import annotations

import json
from typing import Any, Callable, Mapping

PATH = "/device-service/deviceregistration/devices"


def reparse(store) -> int:
    """Which watch recorded each activity, from the archived list entries. No request."""
    n = 0
    known = {r["activity_id"] for r in store.query("SELECT activity_id FROM activities")}
    for r in store.query("SELECT ref_key, payload FROM raw_documents WHERE endpoint = 'activities' ORDER BY id"):
        if r["ref_key"] not in known:
            continue
        try:
            dev = json.loads(r["payload"]).get("deviceId")
        except (TypeError, ValueError, AttributeError):
            continue
        if dev is None:
            continue
        store.upsert("activity_devices", ["activity_id"], {"activity_id": r["ref_key"], "device_id": int(dev)})
        n += 1
    store.conn.commit()
    return n


def store_device(store, entry: Any) -> bool:
    """Record which watch recorded one activity, from its list entry."""
    if not isinstance(entry, Mapping) or entry.get("activityId") is None or entry.get("deviceId") is None:
        return False
    store.upsert("activity_devices", ["activity_id"],
                 {"activity_id": str(entry["activityId"]), "device_id": int(entry["deviceId"])})
    return True


def names(payload: Any) -> list[dict[str, Any]]:
    """`devices` rows from the registration list: id, display name and model key."""
    rows = []
    for d in payload if isinstance(payload, list) else []:
        if not isinstance(d, Mapping) or d.get("deviceId") is None:
            continue
        rows.append({
            "device_id": int(d["deviceId"]),
            "name": d.get("productDisplayName") or d.get("deviceTypeSimpleName") or d.get("displayName"),
            "model": d.get("applicationKey"),
        })
    return rows


def refresh_names(store, fetcher: Callable[[str], Any]) -> int:
    """Ask Garmin what the registered watches are called. One request, never fatal."""
    try:
        payload = fetcher(PATH)
    except Exception:  # noqa: BLE001 - a name is a nicety
        return 0
    store.store_raw("connect", "garmin_devices", "all", payload if payload is not None else [])
    n = 0
    for row in names(payload):
        store.upsert("devices", ["device_id"], row)
        n += 1
    store.conn.commit()
    return n
