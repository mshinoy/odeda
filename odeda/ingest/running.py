"""Running power and dynamics: what a Fenix-class watch records and a Forerunner 245 does not.

Garmin gives these three ways, and all three are kept:

* a **summary** per run (`activity_running_summary`), read from the activity-list entry
  that is already archived: average, normalized and peak power, ground contact time,
  vertical oscillation and ratio, stride length, grade-adjusted speed, the training load
  and its label, seconds in each power zone and the Body Battery it cost;
* the **stream** (`activity_samples`), second by second, from the details document;
* the **laps** (`activity_laps`), per lap, from the splits document.

A run from a watch that records none of these has no summary row and NULL columns, never
zeros: the pages say "not recorded" rather than draw a flat line. Everything here parses
documents that are already archived, so it needs no request: `reparse` rebuilds it all.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Mapping

from . import normalize as norm

log = logging.getLogger(__name__)

#: Our column -> the keys of Garmin's activity-list entry that can supply it.
SUMMARY_FIELDS: dict[str, tuple[str, ...]] = {
    "avg_power_w": ("avgPower", "averagePower"),
    "norm_power_w": ("normPower", "normalizedPower"),
    "max_power_w": ("maxPower",),
    "gct_ms": ("avgGroundContactTime",),
    "vert_osc_cm": ("avgVerticalOscillation",),
    "vert_ratio": ("avgVerticalRatio",),
    "stride_cm": ("avgStrideLength",),
    "gap_mps": ("avgGradeAdjustedSpeed",),
    "training_load": ("activityTrainingLoad",),
    "bb_change": ("differenceBodyBattery",),
}
_POWER_ZONES = tuple(f"powerTimeInZone_{n}" for n in range(1, 6))
#: Present on every run from every watch, so on their own they make no summary.
_ALWAYS_THERE = {"stride_cm"}


def normalize_summary(entry: Any) -> dict[str, Any] | None:
    """One `activity_running_summary` row from an activity-list entry, or None when the
    watch recorded no power or dynamics for it."""
    if not isinstance(entry, Mapping):
        return None
    aid = entry.get("activityId")
    if aid is None:
        return None
    aid = str(aid)
    row: dict[str, Any] = {"activity_id": aid}
    for column, keys in SUMMARY_FIELDS.items():
        row[column] = norm.as_float(norm.pick(entry, *keys))
    zones = [norm.as_float(entry.get(k)) for k in _POWER_ZONES]
    for n, secs in enumerate(zones, 1):
        row[f"power_z{n}_s"] = secs
    label = entry.get("trainingEffectLabel")
    row["te_label"] = str(label) if label else None
    recorded = [c for c in SUMMARY_FIELDS if c not in _ALWAYS_THERE and row[c] is not None]
    # Training load and the label come from any recent Garmin watch; power and form are
    # what mark a watch that records dynamics. Keep the row for either.
    if not recorded and row["te_label"] is None:
        return None
    return row


def store_summary(store, entry: Any) -> bool:
    row = normalize_summary(entry)
    if row is None:
        return False
    store.upsert("activity_running_summary", ["activity_id"], row)
    return True


def reparse(store) -> dict[str, int]:
    """Rebuild the summaries from the archived list entries, and re-read the streams and
    laps whose archived documents carry dynamics but whose stored rows do not yet. No
    request is made, and an unchanged database is left untouched."""
    from . import details as details_mod
    from . import laps as laps_mod

    out = {"summaries": 0, "streams": 0, "laps": 0}
    known = {r["activity_id"] for r in store.query("SELECT activity_id FROM activities")}
    for r in store.query(
        "SELECT ref_key, payload FROM raw_documents WHERE endpoint = 'activities' ORDER BY id"
    ):
        if r["ref_key"] not in known or "avgPower" not in r["payload"] and "activityTrainingLoad" not in r["payload"]:
            continue
        try:
            entry = json.loads(r["payload"])
        except (TypeError, ValueError):
            continue
        if store_summary(store, entry):
            out["summaries"] += 1
    for r in store.query(
        "SELECT ref_key, payload FROM raw_documents WHERE endpoint = 'activity_details' "
        "AND payload LIKE '%directGroundContactTime%' ORDER BY id"
    ):
        if r["ref_key"] not in known:
            continue
        done = store.scalar(
            "SELECT COUNT(*) FROM activity_samples WHERE activity_id = ? AND gct_ms IS NOT NULL",
            (r["ref_key"],),
        )
        if done:
            continue
        rows = details_mod.normalize_details(json.loads(r["payload"]), r["ref_key"])
        details_mod.store_samples(store, r["ref_key"], rows)
        out["streams"] += 1
    for r in store.query(
        "SELECT ref_key, payload FROM raw_documents WHERE endpoint = 'activity_laps' "
        "AND payload LIKE '%\"averagePower\"%' ORDER BY id"
    ):
        if r["ref_key"] not in known:
            continue
        if store.scalar(
            "SELECT COUNT(*) FROM activity_laps WHERE activity_id = ? AND avg_power_w IS NOT NULL",
            (r["ref_key"],),
        ):
            continue
        start = store.scalar("SELECT start_time_utc FROM activities WHERE activity_id = ?", (r["ref_key"],))
        rows = laps_mod.normalize_laps(json.loads(r["payload"]), r["ref_key"], start)
        laps_mod.store_laps(store, r["ref_key"], rows)
        out["laps"] += 1
    store.conn.commit()
    return out
