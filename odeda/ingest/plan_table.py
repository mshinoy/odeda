"""Follow a plan from a pasted table: preview what it would do, then do it.

The calendar is the owner's routine and stays that. A plan from a table is set in the app
and, while it is on, is the main focus: it is what is judged for the sports it covers, and
the calendar goes on being judged for the rest. This module is the seam between the pure
table reader (`plan/table.py`) and the database.

* **Preview writes nothing.** It shows the sessions, where each landed and why, and every
  cell that could not be read.
* **It takes over from a chosen day** (D31), by default the next Monday. Earlier weeks keep
  what they were judged against: nothing before that day is imported, and nothing is
  deleted. The calendar is not touched at all; its sessions are set aside only while
  judging, and only for the sports the plan covers, and they return by themselves after
  the plan's last day or when the plan is stopped.
* **Stopping is one call**, and a stopped plan keeps its rows.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Mapping

from .. import basics as basics_mod
from ..analytics import plan as plan_mod
from ..plan import table as T

log = logging.getLogger("odeda.plan_table")

#: How many weeks of the owner's calendar the usual week is read from.
BASELINE_WEEKS = 6


class PlanTableApplyError(T.PlanTableError):
    """The plan cannot be applied. The message is for the owner."""


#: Sports that compete for the same sessions. A plan replaces the one it competes with; a plan
#: for a sport the other does not touch (a strength plan beside a run plan) runs beside it.
_FAMILY = {
    T.SPORT_RUN: "run", T.SPORT_CROSS: "endurance", T.SPORT_RIDE: "endurance",
    T.SPORT_SWIM: "endurance", T.SPORT_WALK: "endurance", T.SPORT_GYM: "strength",
}


def _families(sports) -> set[str]:
    return {_FAMILY.get(s, s) for s in sports}


def _competing(store, sports) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The plans followed now, split into those the new plan replaces and those it runs beside."""
    mine = _families(sports)
    replaced, beside = [], []
    for old in plan_mod.active_plans(store):
        (replaced if _families(old["sports"]) & mine else beside).append(old)
    return replaced, beside


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0, tzinfo=None).isoformat() + "Z"


def next_monday(today: date) -> date:
    """The Monday after today, always a later day (on a Monday, a week ahead)."""
    return today + timedelta(days=7 - today.weekday())


def _day(text: str | None, what: str) -> date | None:
    if not text:
        return None
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        raise T.PlanTableError(f"{what} must be a date, as 2026-11-30") from None


def _baseline(store, before: date) -> tuple[dict[int, str], set[int]]:
    """The owner's usual week, from the calendar's sessions in the weeks before the plan:
    each weekday's role, and the weekdays they lift on."""
    start = (before - timedelta(weeks=BASELINE_WEEKS)).isoformat()
    rows = [
        r
        for r in plan_mod._sessions(store, start=start, end=before.isoformat())
        if r.get("plan_id") is None and not r.get("own")
    ]
    return T.baseline_roles(rows), T.baseline_gym_days(rows)


def _inputs(
    store, text: str, name: str, race_date: str | None, week1_monday: str | None,
    effective_day: str | None, layout: Mapping[str, int] | None, today: date,
) -> T.Built:
    effective = _day(effective_day, "the day it takes over from") or next_monday(today)
    race = _day(race_date, "the race date")
    first = _day(week1_monday, "the first Monday")
    if race is None and first is None:
        # The calendar's race is the natural anchor: the plan ends where the race is.
        calendar = plan_mod.goal_race(store, today)
        if calendar is not None:
            race = date.fromisoformat(calendar["date"])
    roles, gym_days = _baseline(store, effective)
    return T.build(
        text,
        name=name,
        effective_day=effective,
        race_date=race,
        week1_monday=first,
        baseline=roles,
        gym_days=gym_days,
        layout={int(k): int(v) for k, v in layout.items()} if layout else None,
    )


def preview(
    store, text: str, *, name: str = "", race_date: str | None = None,
    week1_monday: str | None = None, effective_day: str | None = None,
    layout: Mapping[str, int] | None = None, today: date | None = None,
) -> dict[str, Any]:
    """What following this table from `effective_day` would do. Writes nothing."""
    today = today or date.today()
    built = _inputs(store, text, name, race_date, week1_monday, effective_day, layout, today)
    return _describe(store, built, today)


def _describe(store, built: T.Built, today: date) -> dict[str, Any]:
    names = T.WEEKDAY_NAMES
    layout = [
        {
            "plan_weekday": wd,
            "plan_day": names[wd],
            "role": built.roles[wd],
            "my_weekday": built.layout[wd],
            "my_day": names[built.layout[wd]],
            "note": built.layout_notes.get(wd),
        }
        for wd in sorted(built.roles)
    ]
    units = basics_mod.current_units(store)
    weekly = T.weekly_summary(built)
    first_week = min((s.week for s in built.sessions))
    sample = [
        {
            "day": s.day,
            "weekday": names[date.fromisoformat(s.day).weekday()],
            "text": T.describe(s.cell, units),
            "role": s.role,
            "placed": s.placed,
        }
        for s in sorted(built.sessions, key=lambda s: s.day)
        if s.week == first_week
    ]
    sports = set(built.sports) | {"rest"}
    window = [
        r
        for r in plan_mod._sessions(store, start=built.effective_day, end=built.end_day)
        if r.get("plan_id") is None and not r.get("own") and r.get("sport") in sports
    ]
    calendar_race = plan_mod.goal_race(store, today)
    replaced, beside = _competing(store, built.sports)
    previous = [p["name"] for p in replaced]
    race_differs = bool(
        built.goal and calendar_race and calendar_race["date"] != built.goal["date"]
        and calendar_race["date"] >= built.effective_day
    )
    return {
        "name": built.name,
        "weeks": built.weeks,
        "week1_monday": built.week1_monday,
        "effective_day": built.effective_day,
        "first_day": min(s.day for s in built.sessions),
        "last_day": built.end_day,
        "sessions": len(built.sessions),
        "skipped_before": built.skipped_before,
        "sports": built.sports,
        "goal": built.goal,
        "layout": layout,
        "weekly": weekly,
        "sample_week": {"week": first_week, "sessions": sample},
        "unreadable": [
            {"week": u.week, "weekday": names[u.weekday], "text": u.text, "why": u.why}
            for u in built.unreadable
        ],
        "warnings": built.warnings
        + (
            [f"your calendar's race is on {calendar_race['date']}, not {built.goal['date']}"]
            if race_differs and calendar_race and built.goal else []
        ),
        "refused": built.refused,
        "calendar_set_aside": len(window),
        "replaces": previous,
        "alongside": [p["name"] for p in beside],
        "peak_run_km": max((w["run_km"] for w in weekly), default=0.0),
    }


def apply(
    store, text: str, *, name: str = "", race_date: str | None = None,
    week1_monday: str | None = None, effective_day: str | None = None,
    layout: Mapping[str, int] | None = None, today: date | None = None,
) -> dict[str, Any]:
    """Follow the plan from `effective_day`. D31: earlier weeks keep what they had."""
    today = today or date.today()
    built = _inputs(store, text, name, race_date, week1_monday, effective_day, layout, today)
    if built.refused:
        raise PlanTableApplyError(built.refused)
    summary = _describe(store, built, today)

    digest = hashlib.sha256(text.encode("utf-8", "ignore")).hexdigest()[:16]
    raw_id = store.store_raw("plan_table", "plan", f"table-{digest}", {"table": text})
    now = _now()
    effective = built.effective_day
    with store.tx():
        # A plan for the same sports stops where this one takes over; one for other sports
        # (a strength plan beside a run plan) goes on.
        for old in _competing(store, built.sports)[0]:
            store.conn.execute(
                "UPDATE plan_sessions SET withdrawn_at = ? WHERE plan_id = ? "
                "AND withdrawn_at IS NULL AND day >= ?",
                (now, old["id"], effective),
            )
            end = min(old["end_day"], (date.fromisoformat(effective) - timedelta(days=1)).isoformat())
            store.conn.execute(
                "UPDATE plans SET status = 'stopped', stopped_at = ?, end_day = ? WHERE id = ?",
                (now, end, old["id"]),
            )
        cur = store.conn.execute(
            "INSERT INTO plans (name, sports, weeks, week1_monday, start_day, end_day, "
            "goal_day, goal_name, goal_distance_m, layout, status, created_at, raw_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)",
            (
                built.name, json.dumps(built.sports), built.weeks, built.week1_monday, effective,
                built.end_day,
                built.goal["date"] if built.goal else None,
                built.goal["name"] if built.goal else None,
                built.goal["distance_m"] if built.goal else None,
                json.dumps({str(k): v for k, v in built.layout.items()}), now, raw_id,
            ),
        )
        plan_id = int(cur.lastrowid)
        units = basics_mod.current_units(store)
        for s in built.sessions:
            c = s.cell
            store.conn.execute(
                "INSERT INTO plan_sessions (source_id, uid, recurrence_id, day, sport, kind, "
                "planned_min_m, planned_max_m, planned_duration_s, title, description, optional, "
                "alt_cross, parse_source, parse_status, plan_id, raw_id) "
                "VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'plan', 'ok', ?, ?)",
                (
                    f"plan:{plan_id}:{s.week}:{s.plan_weekday}" + (f":{s.order}" if s.order else ""), s.day, s.day, c.sport, c.kind,
                    c.min_m, c.max_m, c.duration_s, T.describe(c, units), c.text,
                    1 if c.optional else 0, 1 if c.alt_cross else 0, plan_id, raw_id,
                ),
            )
    log.info("plan followed: %s, %d sessions from %s", built.name, len(built.sessions), effective)
    return {"status": "ok", "plan_id": plan_id, **summary}


def stop(store, plan_id: int, today: date | None = None) -> dict[str, Any]:
    """Stop following a plan from today: its later sessions are withdrawn (kept, never
    deleted) and the calendar is judged again for every sport."""
    today = today or date.today()
    row = store.query("SELECT id, status FROM plans WHERE id = ?", (plan_id,))
    if not row:
        raise T.PlanTableError("there is no such plan")
    now = _now()
    with store.tx():
        store.conn.execute(
            "UPDATE plan_sessions SET withdrawn_at = ? WHERE plan_id = ? "
            "AND withdrawn_at IS NULL AND day >= ?",
            (now, plan_id, today.isoformat()),
        )
        store.conn.execute(
            "UPDATE plans SET status = 'stopped', stopped_at = ?, "
            "end_day = MIN(end_day, ?) WHERE id = ?",
            (now, (today - timedelta(days=1)).isoformat(), plan_id),
        )
    return {"status": "stopped", "plan_id": plan_id}


def current(store, today: date | None = None) -> list[dict[str, Any]]:
    """The plans being followed, oldest first, each with where it stands; empty with none."""
    today = today or date.today()
    out = []
    for p in plan_mod.active_plans(store):
        behind = (today - date.fromisoformat(p["week1_monday"])).days // 7
        out.append({
            "id": p["id"],
            "name": p["name"],
            "weeks": p["weeks"],
            "week": min(max(behind + 1, 0), p["weeks"]),
            "start_day": p["start_day"],
            "end_day": p["end_day"],
            "goal_day": p["goal_day"],
            "goal_name": p["goal_name"],
            "sports": p["sports"],
            "layout": {T.WEEKDAY_NAMES[int(k)]: T.WEEKDAY_NAMES[v]
                       for k, v in json.loads(p["layout"]).items()},
        })
    return out
