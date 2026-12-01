"""The read-only functions an assistant may call over Odeda's data.

Design rules (FUTURE.md section 23):

* **Read-only.** A tool reads through `store.query` and the analytics modules; none writes.
* **The code does the arithmetic.** A tool returns finished numbers with their units, and a
  `source` that names where they came from, so an answer can be checked.
* **Bounded.** A result is small enough to sit in a prompt: lists are capped and say so.
* **Honest about gaps.** A tool says how many records a figure rests on and what is missing,
  rather than returning a confident number from three runs.

A tool is a `Tool`: a name, a description the model reads, a JSON Schema for its arguments,
and a function. `call` validates the arguments, runs it and never raises: a bad call comes
back as `{"error": ...}` the model can read and correct.
"""

from __future__ import annotations

import sqlite3
import statistics
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Callable, Mapping

from ..analytics import load as load_mod
from ..analytics import performance as perf
from ..analytics import plan as plan_mod
from ..analytics import reports as reports_mod
from ..analytics import weather_effect as weather_mod

#: Every list a tool returns is capped here, and says when it cut.
MAX_ROWS = 60
RUN_TYPES = ("running", "treadmill_running", "trail_running")
SPORT_TYPES: dict[str, tuple[str, ...]] = {
    "running": RUN_TYPES,
    "cycling": ("cycling", "indoor_cycling"),
    "swimming": ("swimming", "lap_swimming", "open_water_swimming"),
    "walking": ("walking",),
    "strength": ("strength_training", "strength"),
}


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    run: Callable[[Any, Mapping[str, Any]], dict[str, Any]]

    def spec(self) -> dict[str, Any]:
        """The tool as a model is told about it (the common JSON-Schema shape)."""
        return {"name": self.name, "description": self.description, "parameters": self.parameters}


def _schema(properties: dict[str, Any], required: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(required),
            "additionalProperties": False}


_DATE = {"type": "string", "description": "A date as 2026-11-30."}
_SPORT = {"type": "string", "enum": sorted(SPORT_TYPES), "description": "The sport."}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _round(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(float(value), digits)


def _avg(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def _day(text: Any, what: str) -> str:
    try:
        return date.fromisoformat(str(text)).isoformat()
    except ValueError:
        raise ValueError(f"{what} must be a date written 2026-11-30") from None


def _types(sport: str) -> tuple[str, ...]:
    if sport not in SPORT_TYPES:
        raise ValueError(f"sport must be one of {', '.join(sorted(SPORT_TYPES))}")
    return SPORT_TYPES[sport]


def _in(types: tuple[str, ...]) -> str:
    return ", ".join("?" for _ in types)


def _capped(rows: list[Any]) -> tuple[list[Any], bool]:
    return rows[:MAX_ROWS], len(rows) > MAX_ROWS


def _pace(seconds: float | None, metres: float | None) -> float | None:
    if not seconds or not metres:
        return None
    return round(seconds / (metres / 1000.0), 1)


def _clock(seconds: float | None) -> str | None:
    return None if seconds is None else perf.hms(seconds)


# ---------------------------------------------------------------------------
# The tools
# ---------------------------------------------------------------------------


def overview(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """What the data holds: its span, the sports, the volume, the body and sleep records."""
    span = store.query(
        "SELECT MIN(day) AS first, MAX(day) AS last, COUNT(*) AS n FROM v_activities_included"
    )[0]
    by_sport = store.query(
        "SELECT activity_type AS sport, COUNT(*) AS sessions, "
        "ROUND(SUM(distance_m) / 1000.0, 1) AS km, ROUND(SUM(moving_time_s) / 3600.0, 1) AS hours "
        "FROM v_activities_included GROUP BY activity_type ORDER BY sessions DESC"
    )
    last = span["last"]
    year_ago = (date.fromisoformat(last) - timedelta(days=365)).isoformat() if last else None
    recent = (
        store.scalar(
            "SELECT ROUND(SUM(distance_m) / 1000.0, 1) FROM v_activities_included "
            f"WHERE activity_type IN ({_in(RUN_TYPES)}) AND day > ?", (*RUN_TYPES, year_ago),
        )
        if year_ago else None
    )
    body = store.query(
        "SELECT MIN(day) AS first, MAX(day) AS last, COUNT(*) AS n FROM body_composition "
        "WHERE weight_kg IS NOT NULL"
    )[0]
    latest_weight = store.scalar(
        "SELECT weight_kg FROM body_composition WHERE weight_kg IS NOT NULL ORDER BY day DESC LIMIT 1"
    )
    return {
        "source": "activities, body_composition, daily_wellness",
        "activities": {"first_day": span["first"], "last_day": last, "count": span["n"]},
        "by_sport": by_sport,
        "run_km_last_365_days": recent,
        "weight": {"first_day": body["first"], "last_day": body["last"],
                   "readings": body["n"], "latest_kg": _round(latest_weight)},
        "wellness_days": store.scalar("SELECT COUNT(*) FROM daily_wellness"),
        "sleep_nights": store.scalar("SELECT COUNT(*) FROM sleep"),
    }


def weekly_summary(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """The last N weeks: sessions, km, hours, load, heart rate, resting HR, HRV, sleep."""
    weeks = int(args.get("weeks", 12))
    rows = reports_mod.weekly_report(store, limit=weeks)
    return {"source": "weekly report", "weeks": rows, "count": len(rows)}


def personal_bests(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """The best time at each standard distance, optionally only since a day."""
    since = _day(args["since"], "since") if args.get("since") else None
    return {"source": "best efforts", "since": since,
            "bests": perf.personal_bests(store, since_day=since)}


def efforts_over_time(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """The best effort at one distance in each year, to see how it has moved."""
    distance = float(args["distance_m"])
    if distance not in perf.STANDARD_DISTANCES:
        raise ValueError(
            "distance_m must be one of " + ", ".join(f"{d:g}" for d in perf.STANDARD_DISTANCES)
        )
    rows = store.query(
        "SELECT substr(b.day, 1, 4) AS year, MIN(b.seconds) AS best_s, COUNT(*) AS efforts "
        "FROM best_efforts b JOIN v_activities_included v ON v.activity_id = b.activity_id "
        f"WHERE b.distance_m = ? AND v.activity_type IN ({_in(perf.BEST_EFFORT_TYPES)}) "
        "GROUP BY year ORDER BY year",
        (distance, *perf.BEST_EFFORT_TYPES),
    )
    years = []
    for r in rows:
        day = store.scalar(
            "SELECT b.day FROM best_efforts b JOIN v_activities_included v ON v.activity_id = b.activity_id "
            f"WHERE b.distance_m = ? AND substr(b.day, 1, 4) = ? AND b.seconds = ? "
            f"AND v.activity_type IN ({_in(perf.BEST_EFFORT_TYPES)}) LIMIT 1",
            (distance, r["year"], r["best_s"], *perf.BEST_EFFORT_TYPES),
        )
        years.append({
            "year": r["year"], "best": _clock(r["best_s"]), "best_s": _round(r["best_s"]),
            "pace_s_per_km": _pace(r["best_s"], distance), "on": day, "efforts_that_year": r["efforts"],
        })
    return {"source": "best efforts", "distance_m": distance, "years": years,
            "note": "Best efforts are the fastest stretch of that length inside any run, "
                    "so a 5K best can come from a longer run."}


def _period(store, sport: str, start: str, end: str) -> dict[str, Any]:
    types = _types(sport)
    acts = store.query(
        "SELECT activity_id, day, distance_m, moving_time_s, avg_hr, avg_speed_mps, "
        "elevation_gain_m, trimp FROM v_activities_included "
        f"WHERE activity_type IN ({_in(types)}) AND day BETWEEN ? AND ? AND distance_m > 0 "
        "AND moving_time_s > 0",
        (*types, start, end),
    )
    days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
    metres = sum(float(a["distance_m"]) for a in acts)
    seconds = sum(float(a["moving_time_s"]) for a in acts)
    with_hr = [a for a in acts if a["avg_hr"]]
    # Pace at the same heart rate: metres per minute per beat, so a faster run at a higher
    # heart rate is not mistaken for fitness. Higher is fitter.
    efficiency = _avg([
        (float(a["distance_m"]) / (float(a["moving_time_s"]) / 60.0)) / float(a["avg_hr"])
        for a in with_hr
    ])
    temps = store.query(
        "SELECT w.temp_c FROM activity_weather w JOIN v_activities_included v ON v.activity_id = w.activity_id "
        f"WHERE v.activity_type IN ({_in(types)}) AND v.day BETWEEN ? AND ? AND w.temp_c IS NOT NULL",
        (*types, start, end),
    )
    daily = store.query(
        "SELECT weight_kg, resting_hr, hrv, total_sleep_s, sleep_score FROM v_daily WHERE day BETWEEN ? AND ?",
        (start, end),
    )

    def col(name: str) -> list[float]:
        return [float(d[name]) for d in daily if d[name] is not None]

    weight, rhr, hrv, sleep = col("weight_kg"), col("resting_hr"), col("hrv"), col("total_sleep_s")
    return {
        "from": start, "to": end, "days": days,
        "sessions": len(acts),
        "km": _round(metres / 1000.0),
        "km_per_week": _round(metres / 1000.0 / (days / 7.0)),
        "sessions_per_week": _round(len(acts) / (days / 7.0), 2),
        "avg_pace_s_per_km": _pace(seconds, metres),
        "avg_hr": _round(_avg([float(a["avg_hr"]) for a in with_hr])),
        "runs_with_heart_rate": len(with_hr),
        "efficiency_m_per_min_per_bpm": _round(efficiency, 3),
        "avg_temp_c": _round(_avg([float(t["temp_c"]) for t in temps])),
        "load_per_week": _round(sum(float(a["trimp"] or 0) for a in acts) / (days / 7.0)),
        "weight_kg": _round(_avg(weight)), "weight_readings": len(weight),
        "resting_hr": _round(_avg(rhr)), "hrv_ms": _round(_avg(hrv)),
        "sleep_h": _round(_avg(sleep) / 3600.0 if sleep else None, 2),
        "sleep_nights": len(sleep),
    }


_DIFF_KEYS = (
    "km_per_week", "sessions_per_week", "avg_pace_s_per_km", "avg_hr",
    "efficiency_m_per_min_per_bpm", "avg_temp_c", "load_per_week", "weight_kg",
    "resting_hr", "hrv_ms", "sleep_h",
)


def compare_periods(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Two stretches of time side by side: what changed between them, to look for why a
    result changed (pace, effort, weight, volume, heat, rest)."""
    sport = str(args.get("sport", "running"))
    a = _period(store, sport, _day(args["a_start"], "a_start"), _day(args["a_end"], "a_end"))
    b = _period(store, sport, _day(args["b_start"], "b_start"), _day(args["b_end"], "b_end"))
    changes = []
    for key in _DIFF_KEYS:
        x, y = a.get(key), b.get(key)
        if x is None or y is None:
            changes.append({"measure": key, "a": x, "b": y, "change": None, "change_pct": None})
            continue
        changes.append({
            "measure": key, "a": x, "b": y, "change": _round(y - x, 3),
            "change_pct": _round((y - x) / x * 100.0) if x else None,
        })
    thin = [
        f"period {name} has {p['sessions']} {sport} sessions" for name, p in (("A", a), ("B", b))
        if p["sessions"] < 5
    ] + [
        f"period {name} has {p['weight_readings']} weight readings" for name, p in (("A", a), ("B", b))
        if p["weight_readings"] < 3
    ]
    return {
        "source": "activities, body_composition, daily_wellness, activity_weather",
        "sport": sport, "a": a, "b": b, "changes": changes,
        "thin_data": thin,
        "caveats": [
            "Efficiency is metres per minute per heartbeat: higher is fitter, so a slower pace "
            "with the same efficiency means the same fitness at an easier effort.",
            "A change in two measures at once does not say which caused the pace change; "
            "this shows what moved, not why.",
        ],
    }


def weather_effect(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """What heat costs the athlete's pace and heart rate, from their own runs."""
    effect = weather_mod.compute_effect(store)
    effect.pop("adjusted", None)
    return {"source": "weather effect", **effect}


def load_status(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Training load now: fitness (CTL), fatigue (ATL), form (TSB) and the weekly ramp."""
    out = load_mod.compute_load(store)
    return {
        "source": "training load", "current": out.get("current"), "ramp_pct": out.get("ramp_pct"),
        "ramp_flag": out.get("ramp_flag"), "warmup_note": out.get("warmup_note"),
        "recent_weeks": (out.get("weeks") or [])[-8:],
    }


_METRICS = {
    "weight_kg": ("v_daily", "weight_kg", 1.0),
    "resting_hr": ("v_daily", "resting_hr", 1.0),
    "hrv_ms": ("v_daily", "hrv", 1.0),
    "sleep_hours": ("v_daily", "total_sleep_s", 3600.0),
    "sleep_score": ("v_daily", "sleep_score", 1.0),
    "vo2max_run": ("v_daily", "vo2max_run", 1.0),
}


def health_trend(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """One body or recovery measure as monthly averages."""
    metric = str(args["metric"])
    if metric not in _METRICS:
        raise ValueError("metric must be one of " + ", ".join(_METRICS))
    months = int(args.get("months", 12))
    _, column, divisor = _METRICS[metric]
    rows = store.query(
        f"SELECT substr(day, 1, 7) AS month, AVG({column}) AS value, COUNT({column}) AS readings "
        f"FROM v_daily WHERE {column} IS NOT NULL GROUP BY month ORDER BY month DESC LIMIT ?",
        (months,),
    )
    series = [
        {"month": r["month"], "avg": _round(float(r["value"]) / divisor, 2), "readings": r["readings"]}
        for r in reversed(rows)
    ]
    return {"source": "daily wellness", "metric": metric, "months": series}


def find_activities(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Activities of one sport in a window, by distance, newest, fastest or longest."""
    sport = str(args.get("sport", "running"))
    types = _types(sport)
    sql = (
        "SELECT activity_id, day, activity_name, distance_m, moving_time_s, avg_hr, "
        "elevation_gain_m FROM v_activities_included "
        f"WHERE activity_type IN ({_in(types)}) AND distance_m > 0 AND moving_time_s > 0"
    )
    params: list[Any] = [*types]
    if args.get("start"):
        sql += " AND day >= ?"
        params.append(_day(args["start"], "start"))
    if args.get("end"):
        sql += " AND day <= ?"
        params.append(_day(args["end"], "end"))
    if args.get("min_km") is not None:
        sql += " AND distance_m >= ?"
        params.append(float(args["min_km"]) * 1000.0)
    if args.get("max_km") is not None:
        sql += " AND distance_m <= ?"
        params.append(float(args["max_km"]) * 1000.0)
    order = {
        "newest": "day DESC", "fastest": "distance_m / moving_time_s DESC",
        "longest": "distance_m DESC",
    }[str(args.get("sort", "newest"))]
    limit = min(int(args.get("limit", 15)), 25)
    rows = store.query(sql + f" ORDER BY {order} LIMIT ?", (*params, limit))
    return {
        "source": "activities",
        "activities": [
            {
                "id": r["activity_id"], "day": r["day"], "name": r["activity_name"],
                "km": _round(float(r["distance_m"]) / 1000.0, 2),
                "time": _clock(r["moving_time_s"]),
                "pace_s_per_km": _pace(r["moving_time_s"], r["distance_m"]),
                "avg_hr": _round(r["avg_hr"]), "climb_m": _round(r["elevation_gain_m"], 0),
            }
            for r in rows
        ],
        "limit": limit,
    }


def plan_status(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """The plan being followed and how the weeks have gone against it."""
    plan = plan_mod.compute_plan(store)
    weeks, cut = _capped(list(plan.get("weeks") or [])[-12:])
    goal = plan_mod.goal_race(store)
    return {
        "source": "plan", "subscribed": plan.get("subscribed"),
        "active_plan": plan.get("active_plan"), "adherence_4wk": plan.get("adherence_4wk"),
        "goal_race": goal, "recent_weeks": weeks, "truncated": cut,
    }


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in (
        Tool("overview",
             "What data there is: the date span, sessions and distance per sport, run km in the last "
             "year, weight readings and sleep nights. Call first when unsure what exists.",
             _schema({}), overview),
        Tool("weekly_summary",
             "The last N weeks, one row each: sessions, run km, hours, training load, average heart "
             "rate, resting heart rate, HRV and sleep.",
             _schema({"weeks": {"type": "integer", "minimum": 1, "maximum": 104}}), weekly_summary),
        Tool("personal_bests",
             "The best time at each standard distance (1 km, 1 mile, 5K, 10K, 15K, half, marathon), "
             "optionally only since a date.",
             _schema({"since": _DATE}), personal_bests),
        Tool("efforts_over_time",
             "The best effort at one standard distance in each year, to see how a time has moved. "
             "Use for 'how has my 5K changed'.",
             _schema({"distance_m": {"type": "number", "enum": list(perf.STANDARD_DISTANCES)}},
                     ("distance_m",)), efforts_over_time),
        Tool("compare_periods",
             "Two periods side by side (volume, pace, heart rate, efficiency, temperature, load, "
             "weight, resting heart rate, HRV, sleep) and what changed. Use to look for why a "
             "result got slower or faster. Shows what moved, not why.",
             _schema({"a_start": _DATE, "a_end": _DATE, "b_start": _DATE, "b_end": _DATE,
                      "sport": _SPORT}, ("a_start", "a_end", "b_start", "b_end")),
             compare_periods),
        Tool("weather_effect",
             "What heat costs this athlete's pace and heart rate, from their own runs.",
             _schema({}), weather_effect),
        Tool("load_status",
             "Training load now: fitness, fatigue, form, the weekly ramp, and the last eight weeks.",
             _schema({}), load_status),
        Tool("health_trend",
             "One body or recovery measure as monthly averages: weight_kg, resting_hr, hrv_ms, "
             "sleep_hours, sleep_score or vo2max_run.",
             _schema({"metric": {"type": "string", "enum": list(_METRICS)},
                      "months": {"type": "integer", "minimum": 1, "maximum": 120}}, ("metric",)),
             health_trend),
        Tool("find_activities",
             "Find activities of a sport in a date or distance window, newest, fastest or longest.",
             _schema({"sport": _SPORT, "start": _DATE, "end": _DATE,
                      "min_km": {"type": "number", "minimum": 0}, "max_km": {"type": "number", "minimum": 0},
                      "sort": {"type": "string", "enum": ["newest", "fastest", "longest"]},
                      "limit": {"type": "integer", "minimum": 1, "maximum": 25}}),
             find_activities),
        Tool("plan_status",
             "The plan being followed, its goal race and how the recent weeks went against it.",
             _schema({}), plan_status),
    )
}


# ---------------------------------------------------------------------------
# Calling a tool
# ---------------------------------------------------------------------------


def specs() -> list[dict[str, Any]]:
    """Every tool as a model is told about it."""
    return [t.spec() for t in TOOLS.values()]


def _check(schema: Mapping[str, Any], args: Mapping[str, Any]) -> None:
    props = schema["properties"]
    unknown = sorted(set(args) - set(props))
    if unknown:
        raise ValueError(f"unknown argument {unknown[0]!r}; it takes {', '.join(props) or 'none'}")
    for name in schema["required"]:
        if name not in args:
            raise ValueError(f"{name} is required")
    for name, value in args.items():
        spec = props[name]
        kind = spec.get("type")
        if kind == "integer":
            if isinstance(value, bool) or not isinstance(value, (int, float)) or int(value) != value:
                raise ValueError(f"{name} must be a whole number")
        elif kind == "number":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} must be a number")
        elif kind == "string" and not isinstance(value, str):
            raise ValueError(f"{name} must be text")
        if "enum" in spec and value not in spec["enum"]:
            raise ValueError(f"{name} must be one of {', '.join(str(v) for v in spec['enum'])}")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if "minimum" in spec and value < spec["minimum"]:
                raise ValueError(f"{name} must be at least {spec['minimum']}")
            if "maximum" in spec and value > spec["maximum"]:
                raise ValueError(f"{name} must be at most {spec['maximum']}")


def call(store, name: str, args: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Run a tool. Never raises: a problem comes back as `{"tool", "error"}`."""
    args = dict(args or {})
    tool = TOOLS.get(name)
    if tool is None:
        return {"tool": name, "error": f"no such tool; the tools are {', '.join(TOOLS)}"}
    try:
        _check(tool.parameters, args)
        return {"tool": name, "args": args, "result": tool.run(store, args)}
    except (ValueError, KeyError, TypeError) as exc:
        return {"tool": name, "args": args, "error": str(exc)}
    except sqlite3.Error as exc:  # a read-only database refusing a write, or a busy file
        return {"tool": name, "args": args, "error": f"the database said: {exc}"}
