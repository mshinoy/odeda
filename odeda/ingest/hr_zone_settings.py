"""Garmin's heart-rate zone setup, kept with its history.

Garmin splits heart rate into five zones from a method (here heart rate reserve), the max and
resting heart rate, and the lactate threshold. Every activity's time-in-zone is counted against
whatever setup was in force that day, so to read "Zone 3" correctly Odeda needs the setup that
went with each run. Garmin only says what it is NOW, so each sync asks, and a dated row is kept
whenever it differs from the last one seen. `since_day` is the day Odeda first saw that setup
(Garmin gives no date), so the oldest row is taken to have held before it too.

The current sign-in is asked first. Each answer is archived before it is read, and archiving
the same answer twice is a no-op, so the archive holds only the changes as well.
"""

from __future__ import annotations

import json
import logging
from datetime import date
from typing import Any, Callable, Mapping

from . import normalize as norm

log = logging.getLogger(__name__)

TABLE = "hr_zone_settings"
PATH = "/biometric-service/heartRateZones/v2"
ENDPOINT = "hr_zone_settings"
#: The account-wide setup; Garmin also lists per-sport ones that differ only when set apart.
DEFAULT_SPORT = "DEFAULT"
#: What identifies a setup. A row is added when any of these differs from the newest row.
FIELDS = ("method", "max_hr", "resting_hr", "lthr_bpm", "zone1_floor", "zone2_floor",
          "zone3_floor", "zone4_floor", "zone5_floor", "resting_auto")


def parse(payload: Any) -> list[dict[str, Any]]:
    """`heartRateZones/v2` -> one setup per sport. Tolerates one object or a list of them."""
    entries = [payload] if isinstance(payload, Mapping) else payload if isinstance(payload, list) else []
    rows: list[dict[str, Any]] = []
    for e in entries:
        if not isinstance(e, Mapping):
            continue
        floors = [norm.as_float(e.get(f"zone{i}Floor")) for i in range(1, 6)]
        if any(f is None for f in floors):
            continue  # not a zone setup
        auto = e.get("restingHrAutoUpdateUsed")
        rows.append({
            "sport": str(e.get("sport") or DEFAULT_SPORT).upper(),
            "method": e.get("trainingMethod"),
            "max_hr": norm.as_float(e.get("maxHeartRateUsed")),
            "resting_hr": norm.as_float(e.get("restingHeartRateUsed")),
            "lthr_bpm": norm.as_float(e.get("lactateThresholdHeartRateUsed")),
            **{f"zone{i}_floor": floors[i - 1] for i in range(1, 6)},
            "resting_auto": None if auto is None else int(bool(auto)),
        })
    return rows


def _latest(store, sport: str) -> dict[str, Any] | None:
    r = store.query(f"SELECT * FROM {TABLE} WHERE sport = ? ORDER BY since_day DESC LIMIT 1", (sport,))
    return dict(r[0]) if r else None


def record(store, rows: list[dict[str, Any]], day: str) -> int:
    """Add a dated row for each setup that differs from the newest one held. Returns how many."""
    added = 0
    for row in rows:
        last = _latest(store, row["sport"])
        if last and all(last[f] == row[f] for f in FIELDS):
            continue
        if last and last["since_day"] > day:
            continue  # an older answer replayed after a newer one is not news
        store.upsert(TABLE, ["sport", "since_day"], {**row, "since_day": day})
        added += 1
    store.conn.commit()
    return added


def refresh(store, fetcher: Callable[[str], Any], today: date | None = None) -> dict[str, Any]:
    """Ask Garmin for the setup and keep a row if it changed. Never raises: a refusal is
    reported (`status: "refused"`) and the sync carries on."""
    day = (today or date.today()).isoformat()
    try:
        payload = fetcher(PATH)
    except Exception as exc:  # noqa: BLE001 - a setup this sign-in cannot read must not stop the sync
        log.warning("garmin heart-rate zones refused: %s", exc)
        return {"status": "refused", "added": 0}
    # One archive key, so asking again for the same answer stores nothing; a changed answer adds a document.
    store.store_raw("connect", ENDPOINT, "current", payload if payload is not None else {})
    rows = parse(payload)
    if not rows:
        return {"status": "empty", "added": 0}
    return {"status": "ok", "added": record(store, rows, day)}


def from_archive(store) -> int:
    """Rebuild the history from the archived answers, oldest first. No request."""
    added = 0
    for r in store.query(
        "SELECT payload, fetched_at FROM raw_documents WHERE endpoint = ? ORDER BY id", (ENDPOINT,)
    ):
        added += record(store, parse(json.loads(r["payload"])), str(r["fetched_at"])[:10])
    return added


def setup_for(settings: list[dict[str, Any]], day: str) -> dict[str, Any] | None:
    """The setup in force on `day` (newest `since_day` not after it); before the oldest row,
    that oldest row, since Garmin's own history is unknown."""
    if not settings:
        return None
    held = [s for s in settings if s["since_day"] <= day]
    return max(held, key=lambda s: s["since_day"]) if held else min(settings, key=lambda s: s["since_day"])


def history(store, sport: str = DEFAULT_SPORT) -> list[dict[str, Any]]:
    """Every dated setup for a sport, oldest first; falls back to the only sport held."""
    rows = [dict(r) for r in store.query(f"SELECT * FROM {TABLE} WHERE sport = ? ORDER BY since_day", (sport,))]
    if not rows:
        sports = [r["sport"] for r in store.query(f"SELECT DISTINCT sport FROM {TABLE}")]
        if len(sports) == 1:
            rows = [dict(r) for r in store.query(f"SELECT * FROM {TABLE} WHERE sport = ? ORDER BY since_day", (sports[0],))]
    return rows
