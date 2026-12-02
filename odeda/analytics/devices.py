"""The watches in a history, and where the history changes hands between them.

A comparison that crosses a watch change compares two instruments: wrist heart rate,
VO2max and Garmin's own load figures can read differently on a new one. This finds the
change from which watch recorded each activity, so a page can mark it and the assistant
can say so. Nothing here corrects any number; it only says where the instrument changed.
"""

from __future__ import annotations

from typing import Any


def watches(store) -> list[dict[str, Any]]:
    """Each watch with its name, first and last activity day and activity count, oldest first."""
    rows = store.query(
        "SELECT d.device_id, dv.name, dv.model, MIN(a.day) AS first_day, MAX(a.day) AS last_day, "
        "COUNT(*) AS activities FROM activity_devices d "
        "JOIN activities a ON a.activity_id = d.activity_id "
        "LEFT JOIN devices dv ON dv.device_id = d.device_id "
        "GROUP BY d.device_id ORDER BY first_day, d.device_id"
    )
    return [dict(r) for r in rows]


#: A watch used for fewer activities than this, and not the one in use now, was borrowed or
#: tried, not switched to.
MIN_ACTIVITIES = 10


def switches(store) -> list[dict[str, Any]]:
    """The days a new watch took over: the first activity day of each watch after the first
    that was used for at least `MIN_ACTIVITIES` activities, or that is the watch of the latest
    activity (a watch bought yesterday has one run and is still the switch)."""
    ws = watches(store)
    if len(ws) < 2:
        return []
    latest = store.scalar(
        "SELECT d.device_id FROM activity_devices d JOIN activities a ON a.activity_id = d.activity_id "
        "ORDER BY a.start_time_utc DESC, a.activity_id DESC LIMIT 1")
    kept = [w for w in ws if w["activities"] >= MIN_ACTIVITIES or w["device_id"] == latest]
    return [{"day": w["first_day"], "device_id": w["device_id"], "name": w["name"]} for w in kept[1:]]


def name_of(w: dict[str, Any]) -> str:
    return w.get("name") or f"watch {w['device_id']}"


def note_for_range(store, start: str | None, end: str | None) -> str | None:
    """A sentence for answers that span a switch (a trend or comparison), else None."""
    hits = [s for s in switches(store) if (start is None or s["day"] > start) and (end is None or s["day"] <= end)]
    if not hits:
        return None
    ws = watches(store)
    first = ws[0]
    s = hits[0]
    return (
        f"A watch change falls inside this range: from {s['day']} activities come from "
        f"{s['name'] or 'a newer watch'}, earlier ones from {name_of(first)}. Wrist heart rate, VO2max "
        "and Garmin's own load figures can read differently between watches, so a step at that date "
        "may be the instrument, not the athlete."
    )


def watch_for(store, activity_id: str) -> dict[str, Any] | None:
    r = store.query(
        "SELECT d.device_id, dv.name FROM activity_devices d LEFT JOIN devices dv ON dv.device_id = d.device_id "
        "WHERE d.activity_id = ?", (activity_id,))
    return dict(r[0]) if r else None
