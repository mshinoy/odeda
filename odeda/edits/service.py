"""Gear service: what each part of a bike needs, what was done, and what is due.

A *service item* is one thing to look after on a gear item: "Chain, replace every
2 500 km", "Full drivetrain clean, every 600 km or 90 days". Its progress is measured
on the gear's **odometer**: `initial_distance_m` plus the distance of the activities
carrying it (the same total the Gear page shows). The *service log* records what was
actually done, with the odometer on that date, so a service logged for last Tuesday
gets last Tuesday's odometer, not today's.

Rules (PLAN D47):

* An item is due by whichever of its distance or day interval comes first.
* Counting starts from the last logged service, or, with none, from the item's
  `base_on` / `base_odometer_m` (the day and odometer it was created, or what the owner
  said when adding it). Nothing about the past is guessed.
* "due soon" is within 15 % of the distance interval or 14 days (or 15 % of a shorter
  day interval); "overdue" is at or past the interval.
* A measurement (chain wear, in %) at or past `wear_limit` makes the part overdue
  whatever its distance, and at or past `wear_warn` makes it due soon.
* Nothing here edits an activity. Templates are offered, never applied silently.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Mapping, Sequence

from ..db.store import Store, utcnow
from . import gear as gear_mod

ACTIONS = ("replace", "service", "check")
LOG_KINDS = ("service", "measurement", "note")
STATUSES = ("ok", "soon", "overdue")
_STATUS_RANK = {"ok": 0, "soon": 1, "overdue": 2}

#: Share of the distance interval left at which an item becomes "due soon".
SOON_FRACTION = 0.15
#: Days left at which a time interval becomes "due soon" (capped at 15 % of a short one).
SOON_DAYS = 14

_ITEM_EDITABLE = (
    "part", "name", "action", "interval_m", "interval_days", "base_on", "base_odometer_m",
    "wear_warn", "wear_limit", "notes", "active",
)
CREATABLE_ITEM = _ITEM_EDITABLE


class ServiceError(ValueError):
    pass


# ---------------------------------------------------------------------------
# Templates. Suggestions, applied only on request. Intervals lean short for dust.
# ---------------------------------------------------------------------------

#: Road bike, as a rider in a dusty, hot place would keep it. `interval_km` is km.
ROAD_BIKE: tuple[dict[str, Any], ...] = (
    {"part": "lube", "name": "Lube the chain", "action": "service", "interval_km": 150, "interval_days": 14},
    {"part": "drivetrain_clean", "name": "Full drivetrain clean", "action": "service",
     "interval_km": 600, "interval_days": 90},
    {"part": "chain_check", "name": "Chain wear check", "action": "check",
     "interval_km": 600, "interval_days": 90,
     "notes": "Log the reading (%) with a chain checker: 0.5 is the warning, 0.75 means replace."},
    {"part": "chain", "name": "Chain", "action": "replace", "interval_km": 2500,
     "wear_warn": 0.5, "wear_limit": 0.75},
    {"part": "cassette", "name": "Cassette", "action": "replace", "interval_km": 7500},
    {"part": "chainrings", "name": "Chainrings", "action": "replace", "interval_km": 9000},
    {"part": "tyres", "name": "Tyres", "action": "replace", "interval_km": 3500},
    {"part": "brake_pads", "name": "Brake pads", "action": "replace", "interval_km": 2500},
    {"part": "cables", "name": "Cables and housing", "action": "replace", "interval_days": 365},
    {"part": "wheels", "name": "Wheels: true, spoke tension", "action": "check",
     "interval_km": 3000, "interval_days": 180},
)

TEMPLATES: dict[str, tuple[dict[str, Any], ...]] = {"road_bike": ROAD_BIKE}

#: Which template a kind of gear is offered.
KIND_TEMPLATES = {"bike": ("road_bike",)}


def template_names(kind: str) -> list[str]:
    return list(KIND_TEMPLATES.get(kind, ()))


# ---------------------------------------------------------------------------
# Odometer
# ---------------------------------------------------------------------------


def odometer_m(store: Store, gear_id: int, on: str | None = None) -> float:
    """The gear's odometer in metres: its starting mileage plus rides up to `on`."""
    row = store.conn.execute("SELECT initial_distance_m FROM gear WHERE gear_id = ?", (gear_id,)).fetchone()
    if row is None:
        raise LookupError(f"no gear {gear_id}")
    sql = (
        "SELECT COALESCE(SUM(v.distance_m), 0) FROM activity_gear ag "
        "JOIN v_activities_included v ON v.activity_id = ag.activity_id WHERE ag.gear_id = ?"
    )
    params: list[Any] = [gear_id]
    if on:
        sql += " AND v.day <= ?"
        params.append(on)
    tracked = store.conn.execute(sql, params).fetchone()[0] or 0.0
    return float(row[0] or 0.0) + float(tracked)


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def _iso(value: Any, what: str = "date") -> str:
    if isinstance(value, date):
        return value.isoformat()
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError as exc:
        raise ServiceError(f"{what} must be an ISO date (YYYY-MM-DD), got {value!r}") from exc


def _pos(value: Any, what: str) -> float | None:
    if value is None or value == "":
        return None
    try:
        v = float(value)
    except (TypeError, ValueError) as exc:
        raise ServiceError(f"{what} must be a number") from exc
    if v <= 0:
        raise ServiceError(f"{what} must be above zero")
    return v


def _nonneg(value: Any, what: str) -> float | None:
    if value is None or value == "":
        return None
    try:
        v = float(value)
    except (TypeError, ValueError) as exc:
        raise ServiceError(f"{what} must be a number") from exc
    if v < 0:
        raise ServiceError(f"{what} cannot be negative")
    return v


def _gear_exists(store: Store, gear_id: int) -> None:
    if store.conn.execute("SELECT 1 FROM gear WHERE gear_id = ?", (gear_id,)).fetchone() is None:
        raise LookupError(f"no gear {gear_id}")


def clean_attrs(payload: Mapping[str, Any], allowed: Sequence[str]) -> dict[str, Any]:
    unknown = sorted(k for k in payload if k not in allowed)
    if unknown:
        raise ServiceError(
            f"unknown service field(s): {', '.join(unknown)}; allowed: {', '.join(sorted(allowed))}"
        )
    return dict(payload)


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------


def _raw_item(store: Store, item_id: int) -> dict[str, Any]:
    row = store.conn.execute("SELECT * FROM gear_service_items WHERE item_id = ?", (item_id,)).fetchone()
    if row is None:
        raise LookupError(f"no service item {item_id}")
    return dict(row)


def create_item(store: Store, gear_id: int, **attrs: Any) -> dict[str, Any]:
    """Add one item. `interval_km` is accepted as a convenience for `interval_m`."""
    _gear_exists(store, gear_id)
    attrs = dict(attrs)
    if "interval_km" in attrs:
        km = _pos(attrs.pop("interval_km"), "interval_km")
        attrs.setdefault("interval_m", None if km is None else km * 1000.0)
    name = str(attrs.get("name") or "").strip()
    if not name:
        raise ServiceError("a service item needs a name")
    action = str(attrs.get("action") or "service").lower()
    if action not in ACTIONS:
        raise ServiceError(f"action must be one of {', '.join(ACTIONS)}")
    interval_m = _pos(attrs.get("interval_m"), "interval_m")
    interval_days = _pos(attrs.get("interval_days"), "interval_days")
    if interval_m is None and interval_days is None:
        raise ServiceError("give an interval in km, in days, or both")
    wear_warn = _pos(attrs.get("wear_warn"), "wear_warn")
    wear_limit = _pos(attrs.get("wear_limit"), "wear_limit")
    if wear_warn and wear_limit and wear_warn > wear_limit:
        raise ServiceError("wear_warn cannot be above wear_limit")
    base_on = _iso(attrs["base_on"], "base_on") if attrs.get("base_on") else date.today().isoformat()
    if attrs.get("base_odometer_m") is not None:
        base_odo = _nonneg(attrs["base_odometer_m"], "base_odometer_m") or 0.0
    else:
        base_odo = odometer_m(store, gear_id, base_on)
    now = utcnow()
    cur = store.conn.execute(
        "INSERT INTO gear_service_items (gear_id, part, name, action, interval_m, interval_days, "
        "base_on, base_odometer_m, wear_warn, wear_limit, notes, active, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            gear_id, str(attrs.get("part") or "other").strip().lower(), name, action, interval_m,
            None if interval_days is None else int(interval_days), base_on, base_odo, wear_warn,
            wear_limit, attrs.get("notes"), int(bool(attrs.get("active", 1))), now, now,
        ),
    )
    store.conn.commit()
    return get_item(store, int(cur.lastrowid))  # type: ignore[arg-type]


def update_item(store: Store, item_id: int, **attrs: Any) -> dict[str, Any]:
    cur_row = _raw_item(store, item_id)
    attrs = dict(attrs)
    if "interval_km" in attrs:
        km = _pos(attrs.pop("interval_km"), "interval_km")
        attrs["interval_m"] = None if km is None else km * 1000.0
    sets: dict[str, Any] = {}
    for key in _ITEM_EDITABLE:
        if key not in attrs:
            continue
        val = attrs[key]
        if key == "name":
            val = str(val or "").strip()
            if not val:
                raise ServiceError("a service item needs a name")
        elif key == "action":
            val = str(val or "").lower()
            if val not in ACTIONS:
                raise ServiceError(f"action must be one of {', '.join(ACTIONS)}")
        elif key in ("interval_m", "wear_warn", "wear_limit"):
            val = _pos(val, key)
        elif key == "interval_days":
            val = _pos(val, key)
            val = None if val is None else int(val)
        elif key == "base_on":
            val = _iso(val, "base_on")
        elif key == "base_odometer_m":
            val = _nonneg(val, key) or 0.0
        elif key == "active":
            val = int(bool(val))
        elif key == "part":
            val = str(val or "other").strip().lower()
        sets[key] = val
    merged = {**cur_row, **sets}
    if merged["interval_m"] is None and merged["interval_days"] is None:
        raise ServiceError("an item needs an interval in km, in days, or both")
    if merged["wear_warn"] and merged["wear_limit"] and merged["wear_warn"] > merged["wear_limit"]:
        raise ServiceError("wear_warn cannot be above wear_limit")
    if sets:
        sets["updated_at"] = utcnow()
        store.conn.execute(
            f"UPDATE gear_service_items SET {', '.join(f'{k} = ?' for k in sets)} WHERE item_id = ?",
            [*sets.values(), item_id],
        )
        store.conn.commit()
    return get_item(store, item_id)


def delete_item(store: Store, item_id: int) -> bool:
    """Remove an item; its log entries stay (their item link is cleared)."""
    cur = store.conn.execute("DELETE FROM gear_service_items WHERE item_id = ?", (item_id,))
    store.conn.commit()
    return cur.rowcount > 0


def apply_template(store: Store, gear_id: int, template: str, base_on: str | None = None) -> dict[str, Any]:
    """Create the template's items the gear does not already have (matched on `part`)."""
    if template not in TEMPLATES:
        raise ServiceError(f"unknown template {template!r}; known: {', '.join(TEMPLATES)}")
    _gear_exists(store, gear_id)
    have = {r["part"] for r in store.query("SELECT part FROM gear_service_items WHERE gear_id = ?", (gear_id,))}
    created, skipped = [], []
    for spec in TEMPLATES[template]:
        if spec["part"] in have:
            skipped.append(spec["part"])
            continue
        attrs = dict(spec)
        if base_on:
            attrs["base_on"] = base_on
        created.append(create_item(store, gear_id, **attrs))
    return {"created": created, "skipped": skipped}


# ---------------------------------------------------------------------------
# Log
# ---------------------------------------------------------------------------


def _last_service(store: Store, item_id: int) -> dict[str, Any] | None:
    row = store.conn.execute(
        "SELECT * FROM gear_service_log WHERE item_id = ? AND kind = 'service' "
        "ORDER BY done_on DESC, log_id DESC LIMIT 1",
        (item_id,),
    ).fetchone()
    return dict(row) if row else None


def _latest_measure(store: Store, item_id: int, since: str) -> dict[str, Any] | None:
    row = store.conn.execute(
        "SELECT * FROM gear_service_log WHERE item_id = ? AND kind = 'measurement' "
        "AND done_on >= ? ORDER BY done_on DESC, log_id DESC LIMIT 1",
        (item_id, since),
    ).fetchone()
    return dict(row) if row else None


def log_entry(
    store: Store,
    gear_id: int,
    *,
    kind: str = "service",
    name: str | None = None,
    part: str | None = None,
    item_id: int | None = None,
    done_on: str | None = None,
    odometer_m_: float | None = None,
    value: float | None = None,
    cost: float | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Write one log row. A `service` against an item resets that item's counting."""
    _gear_exists(store, gear_id)
    if kind not in LOG_KINDS:
        raise ServiceError(f"kind must be one of {', '.join(LOG_KINDS)}")
    item = None
    if item_id is not None:
        item = _raw_item(store, item_id)
        if int(item["gear_id"]) != gear_id:
            raise ServiceError("that service item belongs to another gear item")
    day = _iso(done_on) if done_on else date.today().isoformat()
    if day > (date.today() + timedelta(days=1)).isoformat():
        raise ServiceError("a service cannot be dated in the future")
    odo = _nonneg(odometer_m_, "odometer_m")
    if odo is None:
        odo = odometer_m(store, gear_id, day)
    label = (name or (item["name"] if item else part) or "").strip()
    if not label:
        raise ServiceError("say what was done: a name, a part or a service item")
    if kind == "measurement" and value is None:
        raise ServiceError("a measurement needs a value")
    cost_v = _nonneg(cost, "cost")
    cur = store.conn.execute(
        "INSERT INTO gear_service_log (gear_id, item_id, kind, done_on, odometer_m, part, name, value, "
        "cost, note, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (
            gear_id, item_id, kind, day, odo, (part or (item["part"] if item else None)), label,
            None if value is None else float(value), cost_v, note, utcnow(),
        ),
    )
    store.conn.commit()
    row = store.conn.execute("SELECT * FROM gear_service_log WHERE log_id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


def mark_done(
    store: Store,
    item_id: int,
    *,
    done_on: str | None = None,
    odometer_m_: float | None = None,
    cost: float | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    item = _raw_item(store, item_id)
    entry = log_entry(
        store, int(item["gear_id"]), kind="service", item_id=item_id, done_on=done_on,
        odometer_m_=odometer_m_, cost=cost, note=note,
    )
    return {"entry": entry, "item": get_item(store, item_id)}


def log_measurement(
    store: Store,
    gear_id: int,
    part: str,
    value: float,
    *,
    done_on: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """Record a reading (chain wear, %). It attaches to the gear's `part` item and also
    counts as the done check for its `<part>_check` reminder, if there is one."""
    part = part.strip().lower()
    items = store.query(
        "SELECT item_id, part FROM gear_service_items WHERE gear_id = ? AND part IN (?, ?) AND active = 1",
        (gear_id, part, f"{part}_check"),
    )
    target = next((r for r in items if r["part"] == part), None)
    check = next((r for r in items if r["part"] == f"{part}_check"), None)
    entry = log_entry(
        store, gear_id, kind="measurement", part=part, name=f"{part.replace('_', ' ').capitalize()} wear",
        item_id=None if target is None else int(target["item_id"]), done_on=done_on, value=value, note=note,
    )
    if check is not None:
        log_entry(
            store, gear_id, kind="service", item_id=int(check["item_id"]), done_on=entry["done_on"],
            note=f"reading {value:g} %",
        )
    return entry


def delete_log(store: Store, log_id: int) -> bool:
    """Undo a log entry; the item's last service re-derives from what is left."""
    cur = store.conn.execute("DELETE FROM gear_service_log WHERE log_id = ?", (log_id,))
    store.conn.commit()
    return cur.rowcount > 0


def list_log(store: Store, gear_id: int, limit: int = 200) -> list[dict[str, Any]]:
    return store.query(
        "SELECT * FROM gear_service_log WHERE gear_id = ? ORDER BY done_on DESC, log_id DESC LIMIT ?",
        (gear_id, int(limit)),
    )


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------


def _worse(a: str, b: str) -> str:
    return a if _STATUS_RANK[a] >= _STATUS_RANK[b] else b


def _with_status(
    store: Store, item: dict[str, Any], odo_now: float, today: date, per_week_km: float | None
) -> dict[str, Any]:
    last = _last_service(store, int(item["item_id"]))
    last_on = last["done_on"] if last else item["base_on"]
    last_odo = float(last["odometer_m"]) if last else float(item["base_odometer_m"])
    since_m = max(odo_now - last_odo, 0.0)
    try:
        age_days = max((today - date.fromisoformat(last_on)).days, 0)
    except ValueError:
        age_days = 0

    status, reasons = "ok", []
    km_left = days_left = None
    due_odo = due_on = None
    progress = []

    if item["interval_m"]:
        interval = float(item["interval_m"])
        km_left = (interval - since_m) / 1000.0
        due_odo = last_odo + interval
        progress.append(since_m / interval)
        if since_m >= interval:
            status = _worse(status, "overdue")
            reasons.append(f"{abs(km_left):.0f} km past its {interval / 1000:g} km interval")
        elif since_m >= (1 - SOON_FRACTION) * interval:
            status = _worse(status, "soon")
            reasons.append(f"{km_left:.0f} km left")
    if item["interval_days"]:
        idays = int(item["interval_days"])
        days_left = idays - age_days
        due_on = (date.fromisoformat(last_on) + timedelta(days=idays)).isoformat()
        progress.append(age_days / idays)
        if age_days >= idays:
            status = _worse(status, "overdue")
            reasons.append(f"{-days_left} days past its {idays} day interval")
        elif days_left <= min(SOON_DAYS, SOON_FRACTION * idays):
            status = _worse(status, "soon")
            reasons.append(f"{days_left} days left")

    wear = _latest_measure(store, int(item["item_id"]), last_on)
    wear_value = None if wear is None else wear["value"]
    if wear_value is not None:
        if item["wear_limit"] and wear_value >= item["wear_limit"]:
            status = _worse(status, "overdue")
            reasons.append(f"worn {wear_value:g} % (limit {item['wear_limit']:g} %)")
        elif item["wear_warn"] and wear_value >= item["wear_warn"]:
            status = _worse(status, "soon")
            reasons.append(f"worn {wear_value:g} % (warns at {item['wear_warn']:g} %)")

    # When a distance-only item will fall due at the rider's present pace.
    est_due_on = due_on
    if due_on is None and due_odo is not None and per_week_km:
        weeks = max(km_left or 0.0, 0.0) / per_week_km
        est_due_on = (today + timedelta(days=round(weeks * 7))).isoformat()

    return {
        **item,
        "active": int(item["active"]),
        "last_done_on": last_on,
        "last_done_odometer_m": round(last_odo, 1),
        "last_done_logged": last is not None,
        "since_m": round(since_m, 1),
        "age_days": age_days,
        "km_left": None if km_left is None else round(km_left, 1),
        "days_left": days_left,
        "due_odometer_m": None if due_odo is None else round(due_odo, 1),
        "due_on": est_due_on,
        "progress": round(max(progress), 3) if progress else 0.0,
        "wear_value": wear_value,
        "wear_measured_on": None if wear is None else wear["done_on"],
        "status": status,
        "reason": "; ".join(reasons),
    }


def get_item(store: Store, item_id: int, today: date | None = None) -> dict[str, Any]:
    item = _raw_item(store, item_id)
    gid = int(item["gear_id"])
    return _with_status(store, item, odometer_m(store, gid), today or date.today(), _per_week(store, gid))


def _per_week(store: Store, gear_id: int) -> float | None:
    return gear_mod.get(store, gear_id).get("distance_per_week_km")


def service_overview(store: Store, gear_id: int, today: date | None = None) -> dict[str, Any]:
    """Every item of one gear item with its status, worst first, plus the log."""
    _gear_exists(store, gear_id)
    today = today or date.today()
    odo = odometer_m(store, gear_id)
    per_week = _per_week(store, gear_id)
    rows = store.query(
        "SELECT * FROM gear_service_items WHERE gear_id = ? ORDER BY active DESC, item_id", (gear_id,)
    )
    items = [_with_status(store, r, odo, today, per_week) for r in rows]
    items.sort(key=lambda i: (not i["active"], -_STATUS_RANK[i["status"]], -i["progress"], i["name"]))
    active = [i for i in items if i["active"]]
    kind = store.conn.execute("SELECT kind FROM gear WHERE gear_id = ?", (gear_id,)).fetchone()[0]
    return {
        "gear_id": gear_id,
        "odometer_m": round(odo, 1),
        "items": items,
        "log": list_log(store, gear_id),
        "overdue": sum(1 for i in active if i["status"] == "overdue"),
        "soon": sum(1 for i in active if i["status"] == "soon"),
        "templates": template_names(kind),
    }


def due_items(store: Store, today: date | None = None, include_soon: bool = True) -> list[dict[str, Any]]:
    """Every due or overdue item on gear still in use, worst first. For Today and Ask."""
    out: list[dict[str, Any]] = []
    for g in store.query("SELECT gear_id FROM gear WHERE retired = 0"):
        ov = service_overview(store, int(g["gear_id"]), today)
        name = gear_mod.display_name(gear_mod._raw(store, int(g["gear_id"])) or {})
        for i in ov["items"]:
            if i["active"] and (i["status"] == "overdue" or (include_soon and i["status"] == "soon")):
                out.append({**i, "gear_name": name, "odometer_m": ov["odometer_m"]})
    out.sort(key=lambda i: (-_STATUS_RANK[i["status"]], -i["progress"]))
    return out


def counts_for(store: Store, gear_id: int, today: date | None = None) -> dict[str, int]:
    ov = service_overview(store, gear_id, today)
    return {"service_overdue": ov["overdue"], "service_soon": ov["soon"]}
