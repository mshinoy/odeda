"""Weigh-ins rebuilt from the archive, whichever source archived them.

`body_composition` is written by four paths: Garmin's weight endpoint (rebuilt with the
daily series in `connect.renormalize`), Garmin's own export ZIP, the Google Health sync
and a Fitbit export ZIP. This replays the last three from their raw documents, oldest
first, so a later source still wins a day the way it did when it arrived.
"""

from __future__ import annotations

import json
from typing import Any

from . import fitbit_export as export_mod
from . import normalize as norm

SYNC_ENDPOINT = "fitbit_body"


def _load(text: Any) -> Any:
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def reparse(store) -> dict[str, int]:
    """Rebuild weigh-ins from the export ZIPs and the Google Health sync. No request."""
    out = {"export_zip": 0, "fitbit_sync": 0, "fitbit_export": 0}
    rows = store.query(
        "SELECT id, source, endpoint, ref_key, payload FROM raw_documents "
        "WHERE (source = 'export_zip' AND endpoint = 'body') OR endpoint LIKE 'fitbit_body%' "
        "ORDER BY id"
    )
    # The sync archives weight and body fat as two documents per window; pair them by window.
    fat = {r["ref_key"]: _load(r["payload"]) for r in rows if r["endpoint"] == f"{SYNC_ENDPOINT}:body_fat"}
    for r in rows:
        doc = _load(r["payload"])
        if doc is None:
            continue
        if r["source"] == "export_zip" and r["endpoint"] == "body":
            for row in norm.normalize_weight(doc):
                if row.get("day"):
                    store.upsert("body_composition", ["day"], {**row, "raw_id": r["id"]})
                    out["export_zip"] += 1
        elif r["endpoint"] == f"{SYNC_ENDPOINT}:weight":
            merged = norm.merge_daily([
                *norm.normalize_health_weight(doc),
                *norm.normalize_health_body_fat(fat.get(r["ref_key"]) or {}),
            ])
            for row in merged.values():
                if row.get("weight_kg") is not None:
                    store.upsert("body_composition", ["day"], {**row, "raw_id": r["id"]})
                    out["fitbit_sync"] += 1
        elif r["endpoint"] == SYNC_ENDPOINT:
            weights = [x for x in export_mod.records_of(doc) if export_mod.is_weight_record(x)]
            if not weights:
                continue
            canon = export_mod.canonical_records(weights, export_mod.looks_like_pounds(weights))
            for row in norm.normalize_fitbit_weight(canon):
                store.upsert("body_composition", ["day"], {**row, "raw_id": r["id"]})
                out["fitbit_export"] += 1
    store.conn.commit()
    return out
