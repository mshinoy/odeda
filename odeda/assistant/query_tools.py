"""Two functions for questions the others do not cover: a data dictionary, and a guarded query.

`describe_data` says what the tables hold and in what units. `run_query` runs one SELECT.
The other functions are the first choice, because they return numbers the code has already
checked; this is for the question nobody built a function for ("which weekday am I fastest
on", "how many runs over 10 km in 2025").

**The guard is the database's, not a filter on the text.** SQLite's authorizer sees every
table and column a statement would read, and everything else it would do, and this one
allows only reads of the tables listed here. A statement that writes, attaches a file, sets
a pragma or touches anything off the list is refused when it is compiled. On top of that the
statement runs under a time limit and returns at most `MAX_QUERY_ROWS` rows.

Not readable, on purpose: the raw documents the syncs archive, settings, login sessions, sync
state, and every position (latitude and longitude, route shapes). A question sent to a hosted
model carries whatever a query returns, and where someone lives is not an answer to anything
this assistant is asked.
"""

from __future__ import annotations

import sqlite3
import time
from typing import Any, Mapping

from .toolkit import Tool, _schema

#: Tables and views a query may read.
READABLE = (
    "v_activities", "v_activities_included", "v_daily", "activities", "activity_hr_zones",
    "activity_samples", "activity_laps", "activity_workout_steps", "best_efforts", "sleep",
    "daily_wellness", "hrv_daily", "fitness", "body_composition", "gear", "activity_gear",
    "routes", "route_members", "route_segment_efforts", "plan_sessions", "plans", "plan_links",
    "activity_weather", "overrides", "activity_running_summary",
    "activity_run_walk", "garmin_scores", "body_battery_events", "hr_zone_settings",
    "lab_results", "lab_targets",
)
#: Columns never readable, by (table, column); None for the table means any table.
HIDDEN_COLUMNS = {
    ("activity_samples", "lat"), ("activity_samples", "lon"), ("activity_weather", "lat"),
    ("activity_weather", "lon"), ("routes", "points"), ("routes", "signature"),
    ("routes", "start_lat"), ("routes", "start_lon"), ("routes", "end_lat"), ("routes", "end_lon"),
    ("routes", "centroid_lat"), ("routes", "centroid_lon"),
}
MAX_QUERY_ROWS = 200
MAX_QUERY_CHARS = 24000
QUERY_SECONDS = 5.0

_SELECT, _READ, _FUNCTION, _RECURSIVE = (
    sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE,
)


def _authorizer(denied: list[str]):
    readable = set(READABLE)

    def check(action: int, arg1: str | None, arg2: str | None, db: str | None, source: str | None) -> int:
        if action in (_SELECT, _RECURSIVE):
            return sqlite3.SQLITE_OK
        if action == _FUNCTION:
            return sqlite3.SQLITE_DENY if (arg2 or "").lower() in {"load_extension", "readfile", "writefile", "edit"} \
                else sqlite3.SQLITE_OK
        if action == _READ:
            if arg1 in readable and (arg1, arg2) not in HIDDEN_COLUMNS:
                return sqlite3.SQLITE_OK
            if arg1 in readable and not arg2:  # a table with no column named (count(*))
                return sqlite3.SQLITE_OK
            denied.append(f"{arg1}.{arg2}" if arg2 else str(arg1))
            return sqlite3.SQLITE_DENY
        denied.append(f"an operation other than reading (code {action})")
        return sqlite3.SQLITE_DENY

    return check


def _clean(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, (bytes, bytearray)):
        return f"<{len(value)} bytes>"
    return value


def run_query(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Run one SELECT over the readable tables."""
    sql = str(args["sql"]).strip().rstrip(";").strip()
    if not sql.lower().startswith(("select", "with")):
        raise ValueError("only a SELECT (or WITH ... SELECT) is allowed")
    if ";" in sql:
        raise ValueError("one statement only")
    conn = store.conn
    denied: list[str] = []
    started = time.monotonic()

    def too_slow() -> int:
        return 1 if time.monotonic() - started > QUERY_SECONDS else 0

    conn.set_authorizer(_authorizer(denied))
    conn.set_progress_handler(too_slow, 20000)
    try:
        cur = conn.execute(sql)
        names = [d[0] for d in (cur.description or [])]
        fetched = cur.fetchmany(MAX_QUERY_ROWS + 1)
    except sqlite3.DatabaseError as exc:
        if denied:
            raise ValueError(
                f"not allowed to read {denied[0]}. Readable tables: {', '.join(READABLE)}. "
                "Positions (lat, lon, route shapes) are never readable; describe_data lists the columns."
            ) from None
        if "interrupted" in str(exc):
            raise ValueError(f"the query took longer than {QUERY_SECONDS:g} s; narrow it") from None
        raise ValueError(f"the database said: {exc}") from None
    finally:
        conn.set_progress_handler(None, 0)
        conn.set_authorizer(None)
    rows = [[_clean(v) for v in r] for r in fetched[:MAX_QUERY_ROWS]]
    truncated = len(fetched) > MAX_QUERY_ROWS
    while rows and len(str(rows)) > MAX_QUERY_CHARS:
        rows = rows[: max(1, len(rows) // 2)]
        truncated = True
    return {"source": "your query", "columns": names, "rows": rows, "row_count": len(rows),
            "truncated": truncated,
            "note": "units are the database's: metres, seconds, m/s (pace s/km = 1000 / speed), local dates"}


_ABOUT = {
    "v_activities": "every activity, edits applied. Use v_activities_included for statistics.",
    "v_activities_included": "activities not excluded from stats: the one to query. One row per activity.",
    "v_daily": "one row per day: resting_hr, steps, stress_avg, sleep, hrv, vo2max_run, weight_kg",
    "activity_hr_zones": "seconds per heart-rate zone 1-5 per activity",
    "activity_samples": "the recorded stream per activity (about every 5 s): elapsed_s, distance_m, hr, "
                        "speed_mps, cadence_spm (running: per leg, double for steps/min), power_w, altitude_m. Large: filter by activity_id.",
    "activity_laps": "the watch's laps per activity: duration_s, distance_m, intensity, avg_hr, avg_speed_mps",
    "activity_workout_steps": "the structured workout the watch ran: step targets (SPEED m/s, HEART_RATE bpm, CADENCE spm)",
    "best_efforts": "fastest stretch of each standard distance (m) inside each activity: seconds",
    "sleep": "one row per night (day it ended): stages in seconds, sleep_score, bedtime_local",
    "daily_wellness": "one row per day: resting_hr, steps, stress, body battery, intensity minutes",
    "hrv_daily": "overnight HRV with the 7-day baseline and status",
    "fitness": "vo2max, Garmin training status and readiness, per day",
    "body_composition": "weigh-ins: weight_kg, body_fat_pct",
    "gear": "shoes, bikes, with initial and retirement distances", "activity_gear": "which gear on which activity",
    "routes": "repeated routes (no positions)", "route_members": "which activity ran which route",
    "route_segment_efforts": "per-segment split of each attempt of a route",
    "plan_sessions": "sessions the plan(s) and calendar prescribed: day, sport, kind, planned_min_m; plan_id NULL is the calendar; skip withdrawn_at NOT NULL",
    "plans": "plans followed from a table, with week1_monday, goal and status",
    "activity_weather": "temperature, humidity, wind per outdoor activity",
    "activity_run_walk": "Garmin's run/walk stretches per run: split_type RWD_RUN, RWD_WALK or RWD_STAND, "
                         "start_offset_s, duration_s, distance_m, avg_speed_mps, avg_hr",
    "garmin_scores": "Garmin's own daily scores (race predictions in seconds, endurance score, readiness and "
                     "its factors, load balance with target ranges, sleep need in minutes, Body Battery "
                     "verdict); NULL where Garmin gave none. Not Odeda's numbers.",
    "hr_zone_settings": "Garmin's heart-rate zone setup, one row per change (since_day = the day it was first seen): "
                        "method, max_hr, resting_hr, lthr_bpm, zone1_floor..zone5_floor in bpm, resting_auto",
    "body_battery_events": "what Garmin lists as moving Body Battery: day, activity_id, impact (negative cost), "
                           "duration_s, feedback",
    "lab_results": "blood tests and the like the athlete entered: day, test, value (NULL when the result is a word), "
                   "value_text, unit, reference (the lab's range as printed). Numbers only: do not diagnose or advise.",
    "lab_targets": "the athlete's own target per test: kind 'max' (under) or 'min' (over), value, unit",
    "activity_running_summary": "power and running form per run, only from a watch that records them: "
                                "avg_power_w, norm_power_w, gct_ms, vert_osc_cm, vert_ratio, stride_cm, "
                                "training_load, te_label, power_z1_s..power_z5_s, bb_change",
}


def describe_data(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """What the readable tables hold, with their columns and units."""
    wanted = args.get("table")
    if wanted is not None and wanted not in READABLE:
        raise ValueError(f"table must be one of {', '.join(READABLE)}")
    out = []
    for name in READABLE:
        if wanted and name != wanted:
            continue
        cols = [
            r["name"] for r in store.query(f"PRAGMA table_info({name})")
            if (name, r["name"]) not in HIDDEN_COLUMNS
        ]
        entry: dict[str, Any] = {"table": name, "about": _ABOUT.get(name), "columns": cols}
        if wanted:
            entry["rows"] = store.scalar(f"SELECT COUNT(*) FROM {name}")
        out.append(entry)
    return {
        "source": "schema",
        "units": "distance_m metres; *_s seconds; speed m/s (pace s/km = 1000 / speed); day is a local date "
                 "2026-11-30; activity_type is running, treadmill_running, trail_running, cycling, "
                 "indoor_cycling, swimming, lap_swimming, open_water_swimming, walking, strength_training, other",
        "tables": out,
        "hint": "Prefer the other functions; use run_query for what they do not answer. Join on activity_id.",
    }


TOOLS: tuple[Tool, ...] = (
    Tool("describe_data",
         "The tables run_query can read, their columns and units. Call before writing a query, or with "
         "one table name for its row count.",
         _schema({"table": {"type": "string", "enum": list(READABLE)}}), describe_data),
    Tool("run_query",
         "Run one read-only SQL SELECT (SQLite) over the athlete's data, for a question no other function "
         "answers. At most 200 rows. Query v_activities_included for activities, not activities. "
         "Positions (lat/lon) cannot be read. Use after describe_data.",
         _schema({"sql": {"type": "string", "description": "One SELECT statement."}}, ("sql",)), run_query),
)
