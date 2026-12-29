"""Functions about recovery, the body, the goal race, gear, routes and habits.

The second half of what an athlete asks about: not the run, but what the run came out of
(sleep, stress, readiness, weight), where it is heading (the race, the plan ahead) and the
long view (records, when training happens, which routes and which shoes).

Same rules as `tools.py`: read-only, finished numbers with units, bounded, honest about gaps.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Mapping

from .. import basics as basics_mod
from .. import units as units_mod
from ..analytics import aggregate as agg_mod
from ..analytics import body as body_mod
from ..analytics import catchup as catchup_mod
from ..analytics import forecast as forecast_mod
from ..analytics import garmin_view as garmin_view_mod
from ..analytics import plan as plan_mod
from ..analytics import race_weather as race_weather_mod
from ..analytics import readiness as readiness_mod
from ..analytics import routes as routes_mod
from ..analytics import steer as steer_mod
from ..edits import gear as gear_mod
from ..edits import labs as labs_mod
from ..edits import service as service_mod
from .activity_tools import _bucket
from .toolkit import (
    MAX_ROWS, SPORT_TYPES, Tool, _DATE, _SPORT, _avg, _capped, _clock, _day, _pace, _round, _schema,
)

_DAILY = (
    "SELECT d.day AS day, d.resting_hr, d.steps, CASE WHEN d.stress_avg >= 0 THEN d.stress_avg END AS stress, "
    "d.bb_high, d.bb_low, d.intensity_minutes_mod AS mod_min, d.intensity_minutes_vig AS vig_min, "
    "s.total_sleep_s, s.deep_s, s.rem_s, s.awake_s, s.sleep_score, s.avg_spo2_pct, s.bedtime_local, "
    "h.last_night_avg AS hrv, h.status AS hrv_status, f.training_readiness, f.training_status, f.vo2max_run "
    "FROM daily_wellness d LEFT JOIN sleep s ON s.day = d.day LEFT JOIN hrv_daily h ON h.day = d.day "
    "LEFT JOIN fitness f ON f.day = d.day WHERE d.day BETWEEN ? AND ? ORDER BY d.day"
)


def _hours(seconds: Any) -> float | None:
    return None if seconds is None else _round(float(seconds) / 3600.0, 2)


def recovery_detail(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Sleep stages, resting heart rate, HRV, stress, body battery, steps and readiness,
    day by day (or weekly)."""
    end = _day(args["end"], "end") if args.get("end") else date.today().isoformat()
    start = _day(args["start"], "start") if args.get("start") else (date.fromisoformat(end) - timedelta(days=29)).isoformat()
    by = str(args.get("by", "day"))
    rows = store.query(_DAILY, (start, end))

    def shape(r: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "resting_hr": r["resting_hr"], "steps": r["steps"], "stress": _round(r["stress"], 0),
            "body_battery_high": r["bb_high"], "body_battery_low": r["bb_low"],
            "sleep_h": _hours(r["total_sleep_s"]), "deep_h": _hours(r["deep_s"]), "rem_h": _hours(r["rem_s"]),
            "awake_h": _hours(r["awake_s"]), "sleep_score": r["sleep_score"], "bedtime": r["bedtime_local"],
            "hrv_ms": r["hrv"], "hrv_status": r["hrv_status"], "training_readiness": r["training_readiness"],
            "intensity_minutes": (r["mod_min"] or 0) + 2 * (r["vig_min"] or 0) if r["mod_min"] is not None else None,
        }

    def avg(key: str, source: list[Mapping[str, Any]]) -> float | None:
        return _round(_avg([float(r[key]) for r in source if r.get(key) is not None]), 1)

    totals = {k: avg(k, [shape(r) for r in rows]) for k in
              ("resting_hr", "steps", "stress", "sleep_h", "deep_h", "rem_h", "sleep_score", "hrv_ms", "training_readiness")}
    if by == "week":
        groups: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            groups.setdefault(_bucket(r["day"], "week"), []).append(shape(r))
        series = [{"week_of": k, "days": len(g), **{m: avg(m, g) for m in totals}} for k, g in sorted(groups.items())]
        shown, cut = _capped(series[-MAX_ROWS:][::-1])
        shown = shown[::-1]
    else:
        shown, cut = _capped([{"day": r["day"], **shape(r)} for r in rows][-MAX_ROWS:])
    return {"source": "daily wellness, sleep, HRV, fitness", "from": start, "to": end, "by": by,
            "days_with_data": len(rows), "averages": totals, "series": shown, "truncated": cut or (by == "day" and len(rows) > MAX_ROWS)}


def readiness_now(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Today's readiness score and what it is made of."""
    out = readiness_mod.compute_readiness(store, _day(args["day"], "day") if args.get("day") else None)
    return {"source": "readiness", **{k: out.get(k) for k in
            ("day", "score", "band", "components", "weights", "reasons", "recommendation", "flags", "garmin_training_readiness")}}


def body_trend(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Weight and body fat with the day-to-day noise taken out, and how weight tracks speed."""
    days = int(args.get("days", 365))
    units = basics_mod.current_units(store)
    out = body_mod.compute_body(store, days=days)
    monthly = store.query(
        "SELECT substr(day, 1, 7) AS month, AVG(weight_kg) AS weight_kg, AVG(body_fat_pct) AS body_fat_pct, "
        "COUNT(weight_kg) AS readings FROM body_composition WHERE day >= ? AND weight_kg IS NOT NULL "
        "GROUP BY month ORDER BY month",
        ((date.today() - timedelta(days=days)).isoformat(),),
    )
    return {
        "source": "body composition", "has_data": out.get("has_data"),
        "latest": out.get("latest"), "consistency": out.get("consistency"), "projection": out.get("projection"),
        "monthly": [{"month": r["month"], "weight_kg": _round(r["weight_kg"]),
                     "body_fat_pct": _round(r["body_fat_pct"]), "readings": r["readings"]} for r in monthly[-36:]],
        "speed_vs_weight_recent": (out.get("speed_vs_weight") or [])[-12:],
        "note": "A single weigh-in is mostly hydration (about "
                f"{units_mod.kg_to_unit(0.6, units):.1f} {units_mod.weight_unit(units)} between two mornings); read the "
                "monthly averages, not one reading. speed_index and weight_index are 100 at the start.",
    }


def race_outlook(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """The goal race: days to go, the projected finish, fitness against what the plan needs,
    form on race day, the taper, and where the athlete stands against the plan."""
    race = readiness_mod.compute_race(store)
    fc = forecast_mod.compute_forecast(store, ride_to_run=store.settings.ride_to_run)
    form = dict(fc.get("form") or {})
    form.pop("curve", None)
    return {
        "source": "race panel, forecast, plan",
        "race": race.get("race"), "days_to_go": race.get("days_to_go"), "weeks_to_go": race.get("weeks_to_go"),
        "projection": race.get("projection"), "fitness_now": race.get("ctl_now"),
        "fitness_needed_on_race_day": race.get("ctl_target"), "fitness_gain_needed_per_week": race.get("ctl_per_week_needed"),
        "form_now": race.get("tsb_now"), "weekly_km_recent": (race.get("weekly_km") or [])[-8:],
        "weekly_km_avg_4wk": race.get("weekly_km_avg_4wk"), "weekly_km_target": race.get("weekly_km_target"),
        "targets": race.get("targets"), "recent_bests": race.get("recent_bests"), "notes": race.get("notes"),
        "form_forecast": form, "finish_time_range": fc.get("time"), "taper": fc.get("taper"),
        "long_run": fc.get("long_run"), "against_plan": steer_mod.compute_steer(store),
    }


def race_weather(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Weather on race morning and what the athlete's own heat curve says it costs."""
    out = race_weather_mod.compute_race_weather(store)
    # Per-km and per-degree working figures stay out: the assistant is told `seconds`, in one
    # unit, and the imperial conversion has no safe rename for a slope per degree.
    if out.get("cost"):
        out["cost"] = {k: v for k, v in out["cost"].items()
                       if k not in ("per_km_s", "slope_s_per_km_per_c")}
    return {"source": "race-day weather, heat curve", **out}


def plan_upcoming(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """The sessions still to come in the plan(s) being followed, day by day."""
    today = date.today()
    days = int(args.get("days", 14))
    end = (today + timedelta(days=days)).isoformat()
    judged, _ = plan_mod.judge_all(store, today)
    rows = []
    for j in judged:
        p = j.planned
        if p.day < today.isoformat() or p.day > end or p.ignored:
            continue
        rows.append({
            "day": p.day, "sport": p.sport, "kind": p.kind, "title": p.title,
            "km_min": _round(p.min_m / 1000.0, 1) if p.min_m else None,
            "km_max": _round(p.max_m / 1000.0, 1) if p.max_m else None,
            "optional": bool(p.optional), "verdict": j.verdict,
        })
    rows.sort(key=lambda r: (r["day"], r["sport"]))
    shown, cut = _capped(rows)
    return {"source": "plan", "from": today.isoformat(), "to": end, "sessions": shown, "truncated": cut}


def catchup_path(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """The suggested path to race day: what to run each week from what was really run."""
    out = catchup_mod.compute_catchup(store)
    out["source"] = "plan, activities"
    out["note"] = (
        "Weekly distance follows a fixed +10% ramp from the higher of the 28-day average and the last 7 days; the long run builds +15% a "
        "week and never passes the plan's. It moves the plan's own sessions and invents none. "
        + catchup_mod.LABEL
    )
    return out


def gear_status(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Shoes and bikes: distance on each, when first and last used, and how close to retiring."""
    rows = gear_mod.list_gear(store, include_retired=bool(args.get("include_retired", True)))
    out = []
    for g in rows:
        out.append({
            "name": gear_mod.display_name(g), "kind": g.get("kind"), "retired": bool(g.get("retired")),
            "km": _round(float(g.get("distance_m") or g.get("total_distance_m") or 0) / 1000.0, 0),
            "activities": g.get("activity_count"), "first_used": g.get("first_use"), "last_used": g.get("last_use"),
            "retire_at_km": _round(float(g["retirement_distance_m"]) / 1000.0, 0) if g.get("retirement_distance_m") else None,
        })
        if not g.get("retired"):
            ov = service_mod.service_overview(store, int(g["gear_id"]))
            due = [_service_line(i) for i in ov["items"] if i["active"] and i["status"] != "ok"]
            out[-1]["service"] = {"tracked_items": sum(1 for i in ov["items"] if i["active"]),
                                  "overdue": ov["overdue"], "due_soon": ov["soon"], "due": due}
    return {"source": "gear", "gear": out}


def _service_line(i: Mapping[str, Any]) -> dict[str, Any]:
    """One service item as the assistant reads it: status, why, and the numbers behind it."""
    return {
        "item": i["name"], "part": i["part"], "status": i["status"], "why": i["reason"],
        "km_left": i["km_left"], "days_left": i["days_left"],
        "last_done": i["last_done_on"], "last_done_logged": i["last_done_logged"],
        "interval_km": _round(i["interval_m"] / 1000.0, 0) if i["interval_m"] else None,
        "interval_days": i["interval_days"], "wear_pct": i["wear_value"],
        "next_due_on": i["due_on"],
    }


def service_status(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Bike maintenance: every service item with its status, and the recent service log."""
    rows = gear_mod.list_gear(store, include_retired=False)
    if args.get("gear"):
        want = str(args["gear"]).lower()
        rows = [g for g in rows if want in gear_mod.display_name(g).lower() or want == str(g["gear_id"])]
    out = []
    for g in rows:
        ov = service_mod.service_overview(store, int(g["gear_id"]))
        if not ov["items"] and not ov["log"]:
            continue
        out.append({
            "gear": gear_mod.display_name(g), "kind": g.get("kind"),
            "odometer_km": _round(ov["odometer_m"] / 1000.0, 1),
            "overdue": ov["overdue"], "due_soon": ov["soon"],
            "items": [_service_line(i) for i in ov["items"] if i["active"]],
            "recent_log": [
                {"date": e["done_on"], "kind": e["kind"], "what": e["name"],
                 "at_km": _round(e["odometer_m"] / 1000.0, 0), "reading_pct": e["value"],
                 "cost": e["cost"], "note": e["note"]}
                for e in ov["log"][:int(args.get("log", 10))]
            ],
        })
    note = None if out else "No service items are tracked yet; they are added on the Gear page."
    return {"source": "gear service", "gear": out, "note": note}


def routes_summary(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Repeated routes with their attempts; with a route id, every attempt in order."""
    if args.get("route_id") is not None:
        rid = int(args["route_id"])
        rows = store.query(
            "SELECT a.activity_id, a.day, a.distance_m, a.moving_time_s, a.avg_hr FROM route_members m "
            "JOIN v_activities_included a ON a.activity_id = m.activity_id WHERE m.route_id = ? ORDER BY a.day",
            (rid,),
        )
        if not rows:
            raise ValueError(f"no route {rid} with attempts; routes_summary without an id lists them")
        shown, cut = _capped(rows[-MAX_ROWS:])
        return {"source": "routes", "route_id": rid, "attempts": len(rows), "truncated": cut or len(rows) > MAX_ROWS,
                "history": [{"id": r["activity_id"], "day": r["day"], "km": _round(float(r["distance_m"]) / 1000.0, 2),
                             "time": _clock(r["moving_time_s"]), "pace_s_per_km": _pace(r["moving_time_s"], r["distance_m"]),
                             "avg_hr": _round(r["avg_hr"])} for r in shown]}
    sport = args.get("sport")
    types = SPORT_TYPES.get(str(sport)) if sport else None
    listed = routes_mod.list_routes(store)
    listed = [r for r in listed if not types or r["activity_type"] in types]
    listed.sort(key=lambda r: -(r.get("attempts") or 0))
    return {"source": "routes", "routes": [
        {"route_id": r["route_id"], "name": r["name"], "sport": r["activity_type"], "km": _round(r["distance_m"] / 1000.0, 2),
         "loop": r["is_loop"], "attempts": r["attempts"], "first": r["first_day"], "last": r["last_day"],
         "best_time": _clock(r["best_moving_time_s"]), "avg_time": _clock(r["avg_moving_time_s"]), "avg_hr": _round(r["avg_hr"])}
        for r in listed[:20]
    ], "total_routes": len(listed)}


def habits(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """When the athlete trains (weekday, hour, month), consistency streaks and extremes."""
    sport = args.get("sport")
    f: dict[str, Any] = {}
    if sport:
        f["activity_type"] = SPORT_TYPES[str(sport)][0]
    if args.get("start"):
        f["start"] = _day(args["start"], "start")
    if args.get("end"):
        f["end"] = _day(args["end"], "end")
    patterns = agg_mod.patterns(store, **f)
    streaks = agg_mod.streaks(store, **f)
    return {
        "source": "activities",
        "weekday": [{k: r[k] for k in ("name", "count", "distance_km", "hours")} for r in patterns.get("day_of_week", [])],
        "hour": [{"hour": r["hour"], "count": r["count"]} for r in patterns.get("hour_of_day", []) if r["count"]],
        "month": [{k: r[k] for k in ("name", "count", "distance_km")} for r in patterns.get("month_of_year", patterns.get("months", []))],
        "consistency": streaks,
        "note": "activity_type for a sport covers its main type only (running, not treadmill).",
    }


def garmin_scores(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """What Garmin's own scores say, next to Odeda's: race predictions, readiness and its factors, load balance."""
    v = garmin_view_mod.garmin_view(store)
    if not v["has_data"]:
        return {"source": "Garmin's own scores", "has_data": False,
                "note": "No Garmin scores are stored yet: press Sync (the scores step fetches them)."}
    races = [{**r, "garmin": _clock(r["garmin_s"]), "garmin_first": _clock(r["garmin_first_s"]),
              "your_best": None if r["your_best_s"] is None else _clock(r["your_best_s"])}
             for r in v["races"]]
    proj = v["odeda_projection"]
    return {
        "source": "Garmin's own scores (garmin_scores table)", "since": v["first_day"],
        "race_predictions": races,
        "odeda_projection": None if not proj else {**proj, "time": _clock(proj["seconds"])},
        "readiness": {"garmin": v["readiness"], "odeda": v["odeda_readiness"]},
        "load_balance": v["load_balance"], "latest_readings": v["latest"],
        "sleep_need": v["sleep"], "body_battery": v["battery"],
        "heart_rate_zones": garmin_view_mod.hr_zones_view(store),
        "note": ("These are Garmin's numbers, not Odeda's. Garmin's race predictions come from its VO2max "
                 "estimate and can be far faster than a runner's actual best efforts (compare 'your_best'); "
                 "Odeda's projection comes from real efforts. Report both and say they disagree when they do. "
                 "Times are h:mm:ss; load figures are on Garmin's scale; recovery time is in minutes. "
                 "heart_rate_zones is Garmin's zone setup (floors, max, resting and threshold heart rate in "
                 "bpm) with each change dated by the day Odeda first saw it; zone 5 runs up to max_hr."),
    }


_OPT_SPORT = _SPORT
def lab_results(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """The athlete's lab results, each test against its range, its own past and its target."""
    wanted = str(args.get("test") or "").strip().casefold()
    every = labs_mod.tests(store)
    found = [t for t in every if wanted in t["test"].casefold()]
    # One test asked for by name gets its history; a list of everything stays small.
    detail = bool(wanted) and len(found) <= 5

    def point(r: Mapping[str, Any]) -> dict[str, Any]:
        # "value_text" keeps the lab's own writing; units are the lab's, never converted.
        return {"day": r["day"], "value": r["value_text"], "unit": r["unit"],
                "reference": r["reference"] or None, "against_reference": r["status"]}

    shown, cut = _capped(found)
    out = {
        "source": "lab results the athlete entered",
        "note": "Report the values, ranges and changes as recorded. Do not diagnose or advise.",
        "tests": [
            {
                "test": t["test"], "latest": point(t["latest"]),
                "previous": point(t["previous"]) if t["previous"] else None,
                "change": t["change"],
                "own_target": f"{'under' if t['target']['kind'] == 'max' else 'over'} {t['target']['value']:g}"
                if t["target"] else None,
                "results": len(t["results"]),
                **({"history": [point(r) for r in t["results"][-MAX_ROWS:]]} if detail else {}),
            }
            for t in shown
        ],
        "truncated": cut,
    }
    if wanted and not found:
        out["names_on_record"] = [t["test"] for t in every]
    return out


TOOLS: tuple[Tool, ...] = (
    Tool("recovery_detail",
         "Day by day (or by week): sleep hours and stages, sleep score, bedtime, resting heart rate, HRV and "
         "its status, stress, body battery, steps, intensity minutes, training readiness. Default is the "
         "last 30 days. Use for 'was I tired', 'how did I sleep before X', or recovery over a block.",
         _schema({"start": _DATE, "end": _DATE, "by": {"type": "string", "enum": ["day", "week"]}}), recovery_detail),
    Tool("readiness_now",
         "Today's readiness score and the parts it is built from (sleep, HRV, form, resting heart rate), "
         "with the plain-words reasons and what to do today.",
         _schema({"day": _DATE}), readiness_now),
    Tool("body_trend",
         "Weight and body fat as monthly averages, how often the athlete weighs in, and how speed has "
         "tracked weight. Use for 'is my weight why I am slower'.",
         _schema({"days": {"type": "integer", "minimum": 30, "maximum": 1500}}), body_trend),
    Tool("race_outlook",
         "The goal race: days to go, projected finish, fitness against what the plan needs, form on race "
         "day, finish-time range, taper, long-run check, and where the athlete stands against the plan "
         "with the biggest risks.",
         _schema({}), race_outlook),
    Tool("race_weather",
         "The weather on race morning (typical for the date, or the forecast once in reach, and which "
         "it is) and what this athlete's own heat curve says it adds to the finish time. No cost is "
         "given when the curve is held back for thin data; say so.",
         _schema({}), race_weather),
    Tool("plan_upcoming",
         "The plan sessions still to come in the next N days (default 14): sport, kind, distance, optional.",
         _schema({"days": {"type": "integer", "minimum": 1, "maximum": 60}}), plan_upcoming),
    Tool("catchup_path",
         "A suggested week-by-week path from what the athlete really runs to race day: weekly distance on a "
         "fixed +10% ramp, the long run's own build capped at the plan's, the figure it can reach when "
         "it falls short of the plan, the sessions that matter and the ones cheap to skip, and warnings "
         "(a jump over +15% in actual distance). A suggestion, not coaching. Use for 'what should I run to be "
         "ready', 'can I still get ready', 'how far do I get by race day'.",
         _schema({}), catchup_path),
    Tool("gear_status",
         "Shoes and bikes with the distance on each, first and last use, and retirement limit, and for each the service items that are due or overdue.",
         _schema({"include_retired": {"type": "boolean"}}), gear_status),
    Tool("service_status",
         "Bike maintenance: each service item (chain, cassette, tyres, brake pads, cables, drivetrain "
         "clean...) with its status (ok, soon, overdue), why, km and days left, last done, chain-wear "
         "readings, and the recent service log. Optional gear (name or id) and log (entries to show). "
         "Use for 'what does my bike need', 'when did I last change the chain'.",
         _schema({"gear": {"type": "string"}, "log": {"type": "integer"}}), service_status),
    Tool("routes_summary",
         "Routes the athlete repeats, with attempts, first and last day, best and average time. With a "
         "route_id, every attempt in date order (to see whether a loop is getting faster).",
         _schema({"sport": _OPT_SPORT, "route_id": {"type": "integer", "minimum": 1}}), routes_summary),
    Tool("garmin_scores",
         "Garmin's own numbers next to Odeda's: its race predictions (5k to marathon, with how they moved "
         "and the athlete's best efforts), its training readiness with the factors, its load balance "
         "against target ranges, endurance score, running threshold power, heat acclimation, fitness age, and "
         "the heart-rate zone setup (zone floors, max, resting and threshold heart rate) with how it changed. "
         "Use when asked what Garmin says, or to compare Garmin's view with Odeda's.",
         _schema({}), garmin_scores),
    Tool("lab_results",
         "Blood tests and other lab results the athlete recorded: each test's latest and previous "
         "value, the change, whether it is inside the lab's printed range, and their own target. "
         "Give part of a test's name (for example LDL) for its whole history. Use for 'how has my "
         "cholesterol changed'. Numbers and ranges only, never a diagnosis.",
         _schema({"test": {"type": "string", "description": "Part of a test's name."}}), lab_results),
    Tool("habits",
         "When the athlete trains (by weekday, hour and month) and consistency: streaks, active share of "
         "days, the biggest week.",
         _schema({"sport": _SPORT, "start": _DATE, "end": _DATE}), habits),
)
