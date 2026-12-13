"""Functions about single activities and how activities change over time.

The first group answers "how did that run go": the one activity in full, its intervals (from
the watch's laps and workout when there are any, from the speed stream when there are not),
and how it compares with similar ones. The second group answers "how is it changing": any
measure by week, month or year, optionally for one effort level or distance, and the time
spent in each heart-rate zone.

Same rules as `tools.py`: read-only, finished numbers with units, bounded, honest about gaps.
"""

from __future__ import annotations

import statistics
from datetime import date, timedelta
from typing import Any, Mapping

from .. import basics as basics_mod
from .. import units as units_mod
from ..analytics import detail as detail_mod
from ..analytics import devices as devices_mod
from ..analytics import runwalk as runwalk_mod
from ..analytics import performance as perf
from ..analytics import plan as plan_mod
from ..edits import gear as gear_mod
from .toolkit import (
    MAX_ROWS, SPORT_TYPES, Tool, _DATE, _SPORT, _avg, _capped, _clock, _day, _in, _pace, _round,
    _schema, _types,
)

_ID = {"type": "string", "description": "An activity id, as find_activities returns it."}
_BY = {"type": "string", "enum": ["week", "month", "quarter", "year"], "description": "Period size."}

_SELECT = (
    "activity_id, day, start_time_local, activity_type, activity_name, distance_m, duration_s, "
    "moving_time_s, avg_hr, max_hr, avg_speed_mps, elevation_gain_m, calories, avg_cadence_spm, "
    "avg_power_w, training_effect_aerobic, training_effect_anaerobic, trimp"
)


def _row(store, activity_id: str | None, sport: str | None) -> dict[str, Any]:
    """The activity asked for, or the latest one (of a sport) when no id is given."""
    if activity_id:
        rows = store.query(f"SELECT {_SELECT} FROM v_activities WHERE activity_id = ?", (activity_id,))
        if not rows:
            raise ValueError(f"no activity {activity_id!r}; find_activities lists ids")
        return rows[0]
    if sport:
        types = _types(sport)
        rows = store.query(
            f"SELECT {_SELECT} FROM v_activities_included WHERE activity_type IN ({_in(types)}) "
            "ORDER BY start_time_local DESC LIMIT 1", types,
        )
    else:
        rows = store.query(f"SELECT {_SELECT} FROM v_activities_included ORDER BY start_time_local DESC LIMIT 1")
    if not rows:
        raise ValueError("there are no activities")
    return rows[0]


def _summary(r: Mapping[str, Any]) -> dict[str, Any]:
    dist, moving = r.get("distance_m"), r.get("moving_time_s")
    return {
        "id": r["activity_id"], "day": r["day"], "start": r["start_time_local"],
        "type": r["activity_type"], "name": r["activity_name"],
        "km": _round(float(dist) / 1000.0, 2) if dist else None,
        "moving_time": _clock(moving) if moving else None,
        "elapsed_time": _clock(r.get("duration_s")) if r.get("duration_s") else None,
        "pace_s_per_km": _pace(moving, dist),
        "avg_hr": _round(r.get("avg_hr")), "max_hr": _round(r.get("max_hr"), 0),
        "avg_cadence_spm": _round(r.get("avg_cadence_spm"), 0),
        "avg_power_w": _round(r.get("avg_power_w"), 0),
        "climb_m": _round(r.get("elevation_gain_m"), 0), "calories": _round(r.get("calories"), 0),
        "aerobic_training_effect": _round(r.get("training_effect_aerobic")),
        "anaerobic_training_effect": _round(r.get("training_effect_anaerobic")),
        "load_trimp": _round(r.get("trimp")),
    }


def _samples(store, activity_id: str) -> list[dict[str, Any]]:
    return store.query(
        "SELECT elapsed_s, distance_m, hr, speed_mps, cadence_spm FROM activity_samples "
        "WHERE activity_id = ? ORDER BY elapsed_s", (activity_id,),
    )


def _halves(splits: list[dict[str, Any]], split_m: float = 1000.0, word: str = "km") -> dict[str, Any] | None:
    """First half against second half by moving time, to say whether it was paced evenly.
    `split_m` is how long a split is, so the paces stay seconds per kilometre either way;
    `word` names the split ("km", or "mile" when they are a mile long)."""
    full = [s for s in splits if s["seconds"] and s["seconds"] > 0]
    if len(full) < 4:
        return None
    mid = len(full) // 2
    first, second = full[:mid], full[len(full) - mid:]
    per_km = 1000.0 / split_m
    a = statistics.fmean(s["seconds"] for s in first) * per_km
    b = statistics.fmean(s["seconds"] for s in second) * per_km
    return {
        "first_half_pace_s_per_km": _round(a), "second_half_pace_s_per_km": _round(b),
        "second_half_slower_by_s_per_km": _round(b - a),
        f"fastest_{word}": min(full, key=lambda s: s["seconds"])["km"],
        f"slowest_{word}": max(full, key=lambda s: s["seconds"])["km"],
    }


def _context(store, r: Mapping[str, Any]) -> dict[str, Any]:
    """What the athlete walked into the activity with: sleep, resting rate, recent training."""
    day = r["day"]
    types = _types({v: k for k, vs in SPORT_TYPES.items() for v in vs}.get(r["activity_type"], "running"))
    daily = store.query(
        "SELECT resting_hr, total_sleep_s, sleep_score, hrv, weight_kg FROM v_daily WHERE day = ?", (day,)
    )
    d = daily[0] if daily else {}
    prev = store.query(
        "SELECT day FROM v_activities_included WHERE day < ? ORDER BY start_time_local DESC LIMIT 1", (day,)
    )
    week_ago = (date.fromisoformat(day) - timedelta(days=7)).isoformat()
    prior = store.query(
        f"SELECT COUNT(*) AS n, COALESCE(SUM(distance_m), 0) AS m FROM v_activities_included "
        f"WHERE activity_type IN ({_in(types)}) AND day >= ? AND day < ?", (*types, week_ago, day),
    )[0]
    return {
        "slept_h": _round(d["total_sleep_s"] / 3600.0, 1) if d.get("total_sleep_s") else None,
        "sleep_score": d.get("sleep_score"), "resting_hr": d.get("resting_hr"), "hrv_ms": d.get("hrv"),
        "weight_kg": _round(d.get("weight_kg")),
        "days_since_any_activity": (date.fromisoformat(day) - date.fromisoformat(prev[0]["day"])).days if prev else None,
        "same_sport_in_previous_7_days": {"sessions": prior["n"], "km": _round(float(prior["m"]) / 1000.0)},
    }


def _power_and_form(store, aid: str) -> dict[str, Any] | None:
    """Power, ground contact, bounce, stride and stamina, when the watch recorded them."""
    rows = store.query("SELECT * FROM activity_running_summary WHERE activity_id = ?", (aid,))
    run = detail_mod.running_summary(rows[0] if rows else None, store, aid)
    if run is None:
        return None
    zone_s = run.pop("power_zone_s")
    out = {k: (_round(v, 1) if isinstance(v, float) else v) for k, v in run.items() if v is not None}
    out["power_zone_minutes"] = None if zone_s is None else [_round((z or 0) / 60.0, 1) for z in zone_s]
    out["units"] = ("watts; ground contact ms; bounce (vert_osc) and stride cm; vert_ratio percent; "
                    "gap_mps grade-adjusted speed m/s; stamina percent; training_load is Garmin's own scale")
    return out


def activity_detail(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """One activity in full. With no id, the latest (of a sport, when given)."""
    r = _row(store, args.get("activity_id"), args.get("sport"))
    aid = r["activity_id"]
    zones = store.query(
        "SELECT zone, seconds FROM activity_hr_zones WHERE activity_id = ? ORDER BY zone", (aid,)
    )
    total_z = sum(float(z["seconds"]) for z in zones)
    samples = _samples(store, aid)
    # A mile long for someone who reads miles; the split number is then named "mile".
    imperial = basics_mod.current_units(store).distance == "mi"
    split_m = units_mod.METRES_PER_MILE if imperial else 1000.0
    splits = detail_mod.km_splits(samples, split_m, basics_mod.current_units(store))
    capped, cut = _capped(splits)
    if imperial:
        capped = [{"mile": s["km"], **{k: v for k, v in s.items() if k not in ("km", "pace")}}
                  for s in capped]
    ef = perf.efficiency_factor(float(r["distance_m"] or 0), float(r["moving_time_s"] or 0), float(r["avg_hr"] or 0)) if samples else None
    dec = perf.aerobic_decoupling(
        [float(s["elapsed_s"]) for s in samples], [float(s["distance_m"] or 0) for s in samples],
        [s["hr"] for s in samples],
    ) if samples else None
    bests = store.query(
        "SELECT distance_m, seconds FROM best_efforts WHERE activity_id = ? ORDER BY distance_m", (aid,)
    )
    weather = store.query(
        "SELECT temp_c, feels_like_c, humidity_pct, wind_kmh, precip_mm, cloud_pct FROM activity_weather "
        "WHERE activity_id = ?", (aid,),
    )
    route = store.query(
        "SELECT r.route_id, r.name, r.distance_m FROM route_members m JOIN routes r ON r.route_id = m.route_id "
        "WHERE m.activity_id = ?", (aid,),
    )
    laps = store.scalar("SELECT COUNT(*) FROM activity_laps WHERE activity_id = ?", (aid,))
    steps = store.scalar("SELECT COUNT(*) FROM activity_workout_steps WHERE activity_id = ?", (aid,))
    session = plan_mod.session_for_activity(store, aid).get("session")
    plan = None
    if session:
        p = session.get("planned") or session
        plan = {k: p.get(k) for k in ("day", "title", "kind", "planned_min_m", "planned_max_m") if k in p}
        plan["verdict"] = session.get("verdict")
        plan["done_m"] = session.get("actual_m")
    return {
        "source": "activity, laps, workout, stream, weather, plan",
        "activity": _summary(r),
        "heart_rate_zones": [
            {"zone": z["zone"], "minutes": _round(float(z["seconds"]) / 60.0),
             "share_pct": _round(100.0 * float(z["seconds"]) / total_z, 0) if total_z else None}
            for z in zones
        ],
        ("mile_splits" if imperial else "km_splits"): capped, "km_splits_truncated": cut,
        "pacing": _halves(splits, split_m, "mile" if imperial else "km"),
        "efficiency_factor": None if ef is None else round(ef, 3),
        "aerobic_decoupling_pct": None if dec is None else round(dec, 2),
        "best_efforts_inside": [
            {"distance": perf.DISTANCE_LABELS.get(b["distance_m"], f"{b['distance_m']:g} m"),
             "time": _clock(b["seconds"])} for b in bests
        ],
        "weather": weather[0] if weather else None,
        "power_and_form": _power_and_form(store, aid),
        "gear": [g.get("display_name") for g in gear_mod.for_activity(store, aid)],
        "route": route[0] if route else None,
        "plan_session": plan,
        "context": _context(store, r),
        "laps_recorded": laps, "workout_steps_recorded": steps,
        "next": "activity_intervals reads the run's intervals; similar_activities compares it with "
                "like runs.",
    }


def activity_intervals(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """The intervals of one activity: judged against the workout when the watch ran one,
    otherwise found in the speed stream."""
    r = _row(store, args.get("activity_id"), args.get("sport"))
    aid = r["activity_id"]
    laps = store.query(
        "SELECT lap_index, start_offset_s, duration_s, distance_m, intensity, wkt_step_index, avg_hr, "
        "max_hr, avg_speed_mps, avg_cadence_spm, avg_power_w, gct_ms FROM activity_laps WHERE activity_id = ? ORDER BY lap_index",
        (aid,),
    )
    steps = store.query(
        "SELECT workout_index, step_index, intensity, duration_type, duration_value, target_type, "
        "target_value, target_low, target_high FROM activity_workout_steps WHERE activity_id = ? "
        "ORDER BY workout_index, step_index", (aid,),
    )
    samples = _samples(store, aid)
    out: dict[str, Any] = {"source": "laps, workout steps, stream", "activity": _summary(r)}
    if steps and laps:
        first = steps[0]["workout_index"]
        steps = [s for s in steps if s["workout_index"] == first]
        judged = detail_mod.judge_laps(laps, steps, samples, basics_mod.current_units(store))
        capped, cut = _capped(judged)
        out.update(
            kind="structured workout",
            how="Each lap is held against its workout step: the planned length and the target "
                "pace, heart rate or cadence the watch was given.",
            summary=detail_mod.adherence_summary(judged, steps),
            laps=capped, laps_truncated=cut,
        )
        return out
    found = detail_mod.find_efforts(samples, basics_mod.current_units(store))
    out["kind"] = "found in the stream" if found["has_efforts"] else "no intervals"
    out["how"] = (
        "The watch recorded no structured workout, so there is no plan to judge against. The faster "
        "and slower stretches below are read from the speed stream; compare them with what the "
        "athlete says they meant to do."
    )
    if laps and not steps:
        out["note"] = f"The watch has {len(laps)} laps but no workout steps (manual or auto laps)."
    if found["has_efforts"]:
        stretches, cut = _capped(found.pop("stretches"))
        out.update(found=found, stretches=stretches, stretches_truncated=cut)
    else:
        out["found"] = found
    return out


def interval_history(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Structured workouts over time, each reduced to how well its targets were met."""
    start = _day(args["start"], "start") if args.get("start") else (date.today() - timedelta(days=365)).isoformat()
    end = _day(args["end"], "end") if args.get("end") else date.today().isoformat()
    limit = min(int(args.get("limit", 15)), 25)
    ids = store.query(
        "SELECT DISTINCT v.activity_id, v.day, v.activity_name, v.distance_m FROM v_activities_included v "
        "JOIN activity_workout_steps w ON w.activity_id = v.activity_id AND w.target_type IN "
        "('SPEED', 'HEART_RATE', 'CADENCE') WHERE v.day BETWEEN ? AND ? ORDER BY v.day DESC LIMIT ?",
        (start, end, limit),
    )
    rows = []
    for a in ids:
        laps = store.query(
            "SELECT lap_index, start_offset_s, duration_s, distance_m, intensity, wkt_step_index, avg_hr, "
            "max_hr, avg_speed_mps, avg_cadence_spm, avg_power_w, gct_ms FROM activity_laps WHERE activity_id = ?", (a["activity_id"],),
        )
        steps = store.query(
            "SELECT workout_index, step_index, intensity, duration_type, duration_value, target_type, "
            "target_value, target_low, target_high FROM activity_workout_steps WHERE activity_id = ? "
            "ORDER BY workout_index, step_index", (a["activity_id"],),
        )
        if not laps or not steps:
            continue
        steps = [s for s in steps if s["workout_index"] == steps[0]["workout_index"]]
        summary = detail_mod.adherence_summary(
            detail_mod.judge_laps(laps, steps, _samples(store, a["activity_id"]), basics_mod.current_units(store)), steps
        )
        rows.append({"id": a["activity_id"], "day": a["day"], "name": a["activity_name"],
                     "km": _round(float(a["distance_m"] or 0) / 1000.0, 1), **summary})
    on = sum(r["laps_on_target"] for r in rows)
    scored = sum(r["laps_with_target"] for r in rows)
    return {
        "source": "laps, workout steps, stream", "from": start, "to": end, "workouts": rows,
        "overall": {"workouts": len(rows), "laps_with_target": scored, "laps_on_target": on,
                    "on_target_pct": _round(100.0 * on / scored, 0) if scored else None},
        "note": "Only workouts the watch ran with a pace, heart-rate or cadence target are here.",
    }


def similar_activities(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """An activity against the athlete's other activities of about the same distance."""
    r = _row(store, args.get("activity_id"), args.get("sport"))
    aid, dist = r["activity_id"], float(r["distance_m"] or 0)
    if dist <= 0:
        raise ValueError("this activity has no distance to compare on")
    sport = {v: k for k, vs in SPORT_TYPES.items() for v in vs}.get(r["activity_type"])
    if sport is None:
        raise ValueError("similar_activities covers running, cycling, swimming, walking and strength")
    types = SPORT_TYPES[sport]
    share = float(args.get("distance_share", 0.2))
    units = basics_mod.current_units(store)
    lo, hi = dist * (1 - share), dist * (1 + share)
    year = (date.fromisoformat(r["day"]) - timedelta(days=int(args.get("days", 400)))).isoformat()
    others = store.query(
        f"SELECT {_SELECT} FROM v_activities_included WHERE activity_type IN ({_in(types)}) "
        "AND activity_id != ? AND distance_m BETWEEN ? AND ? AND moving_time_s > 0 AND day >= ? "
        "AND day <= ? ORDER BY day DESC", (*types, aid, lo, hi, year, r["day"]),
    )

    def view(a: Mapping[str, Any]) -> dict[str, Any]:
        ef = perf.efficiency_factor(float(a["distance_m"]), float(a["moving_time_s"]), float(a["avg_hr"] or 0)) if a["avg_hr"] else None
        return {"id": a["activity_id"], "day": a["day"], "km": _round(float(a["distance_m"]) / 1000.0, 2),
                "pace_s_per_km": _pace(a["moving_time_s"], a["distance_m"]), "avg_hr": _round(a["avg_hr"]),
                "efficiency_factor": None if ef is None else round(ef, 3)}

    mine = view(r)
    paces = [x["pace_s_per_km"] for x in map(view, others) if x["pace_s_per_km"]]
    rank = (1 + sum(1 for p in paces if p < (mine["pace_s_per_km"] or 1e9))) if paces else None
    same_hr = None
    if r["avg_hr"]:
        band = [a for a in others if a["avg_hr"] and abs(float(a["avg_hr"]) - float(r["avg_hr"])) <= 5]
        if band:
            same_hr = {
                "within_bpm": 5, "runs": len(band),
                "median_pace_s_per_km": _round(statistics.median(_pace(a["moving_time_s"], a["distance_m"]) for a in band)),
                "this_pace_s_per_km": mine["pace_s_per_km"],
            }
    hrs = [float(a["avg_hr"]) for a in others if a["avg_hr"]]
    return {
        "source": "activities",
        "this": mine, "compared_with": f"{len(others)} {sport} activities of {units_mod.metres_to_unit(lo, units):.1f}-"
        f"{units_mod.metres_to_unit(hi, units):.1f} {units_mod.distance_unit(units)} "
        f"between {year} and {r['day']}",
        "typical": {
            "median_pace_s_per_km": _round(statistics.median(paces)) if paces else None,
            "best_pace_s_per_km": _round(min(paces)) if paces else None,
            "median_avg_hr": _round(statistics.median(hrs)) if hrs else None,
        },
        "this_pace_rank": None if rank is None else f"{rank} of {len(paces) + 1} (1 is fastest)",
        "at_same_heart_rate": same_hr,
        "recent_similar": [view(a) for a in others[:8]],
        "thin_data": None if len(others) >= 5 else f"only {len(others)} similar activities, so read it loosely",
        "watch_note": devices_mod.note_for_range(store, year, r["day"]),
    }


# ---------------------------------------------------------------------------
# Measures over time
# ---------------------------------------------------------------------------


def _bucket(day: str, by: str) -> str:
    d = date.fromisoformat(day)
    if by == "week":
        return (d - timedelta(days=d.weekday())).isoformat()
    if by == "quarter":
        return f"{d.year}-Q{(d.month - 1) // 3 + 1}"
    if by == "year":
        return str(d.year)
    return day[:7]


def _filtered(store, args: Mapping[str, Any]) -> list[dict[str, Any]]:
    sport = str(args.get("sport", "running"))
    types = _types(sport)
    sql = (f"SELECT {_SELECT} FROM v_activities_included WHERE activity_type IN ({_in(types)}) "
           "AND distance_m > 0 AND moving_time_s > 0")
    params: list[Any] = [*types]
    for key, col, op, scale in (
        ("start", "day", ">=", None), ("end", "day", "<=", None),
        ("min_km", "distance_m", ">=", 1000.0), ("max_km", "distance_m", "<=", 1000.0),
        ("min_hr", "avg_hr", ">=", None), ("max_hr", "avg_hr", "<=", None),
    ):
        if args.get(key) is not None:
            sql += f" AND {col} {op} ?"
            params.append(_day(args[key], key) if col == "day" else float(args[key]) * (scale or 1.0))
    return store.query(sql + " ORDER BY day", params)


def activity_series(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Volume, pace, heart rate and efficiency by week, month, quarter or year."""
    by = str(args.get("by", "month"))
    acts = _filtered(store, args)
    groups: dict[str, list[dict[str, Any]]] = {}
    for a in acts:
        groups.setdefault(_bucket(a["day"], by), []).append(a)
    form = {
        r["activity_id"]: r for r in store.query(
            "SELECT activity_id, avg_power_w, gct_ms, vert_osc_cm FROM activity_running_summary")
    }
    drop = {
        r["activity_id"]: float(r["first"]) - float(r["last"]) for r in store.query(
            "SELECT s.activity_id, "
            "(SELECT stamina_pct FROM activity_samples a WHERE a.activity_id = s.activity_id "
            " AND a.stamina_pct IS NOT NULL ORDER BY a.elapsed_s LIMIT 1) AS first, "
            "(SELECT stamina_pct FROM activity_samples a WHERE a.activity_id = s.activity_id "
            " AND a.stamina_pct IS NOT NULL ORDER BY a.elapsed_s DESC LIMIT 1) AS last "
            "FROM (SELECT DISTINCT activity_id FROM activity_samples WHERE stamina_pct IS NOT NULL) s")
    }
    rows = []
    for key in sorted(groups):
        g = groups[key]
        metres = sum(float(a["distance_m"]) for a in g)
        seconds = sum(float(a["moving_time_s"]) for a in g)
        hr = [float(a["avg_hr"]) for a in g if a["avg_hr"]]
        cad = [float(a["avg_cadence_spm"]) for a in g if a["avg_cadence_spm"]]
        efs = [perf.efficiency_factor(float(a["distance_m"]), float(a["moving_time_s"]), float(a["avg_hr"])) for a in g if a["avg_hr"]]
        forms = [form[a["activity_id"]] for a in g if a["activity_id"] in form]
        rows.append({
            "period": key, "sessions": len(g), "km": _round(metres / 1000.0), "hours": _round(seconds / 3600.0, 2),
            "pace_s_per_km": _pace(seconds, metres), "avg_hr": _round(_avg(hr)),
            "avg_cadence_spm": _round(_avg(cad), 0),
            "efficiency_factor": _round(_avg([e for e in efs if e]), 3),
            "climb_m": _round(sum(float(a["elevation_gain_m"] or 0) for a in g), 0),
            "load_trimp": _round(sum(float(a["trimp"] or 0) for a in g)),
            "longest_km": _round(max(float(a["distance_m"]) for a in g) / 1000.0, 1),
            # Only from a watch that records them; null for the months before it.
            "avg_power_w": _round(_avg([f["avg_power_w"] for f in forms if f["avg_power_w"]]), 0),
            "avg_ground_contact_ms": _round(_avg([f["gct_ms"] for f in forms if f["gct_ms"]]), 0),
            "avg_bounce_cm": _round(_avg([f["vert_osc_cm"] for f in forms if f["vert_osc_cm"]]), 1),
            "avg_stamina_drop_pct": _round(_avg([drop[a["activity_id"]] for a in g if a["activity_id"] in drop]), 0),
            "runs_with_power_and_form": sum(1 for f in forms if f["avg_power_w"] or f["gct_ms"]),
        })
    shown = rows[-MAX_ROWS:]
    return {
        "source": "activities", "sport": str(args.get("sport", "running")), "by": by,
        "filters": {k: args[k] for k in ("start", "end", "min_km", "max_km", "min_hr", "max_hr") if args.get(k) is not None},
        "watch_note": devices_mod.note_for_range(
            store, args.get("start") or (acts[0]["day"] if acts else None), args.get("end") or (acts[-1]["day"] if acts else None)),
        "periods": shown, "truncated": len(rows) > len(shown), "activities_counted": len(acts),
        "note": "pace is total time over total distance. efficiency_factor is speed per heartbeat: higher "
                "is fitter. Filter by min_hr/max_hr to compare pace at the same effort. Power and form columns "
                "(avg_power_w, avg_ground_contact_ms, avg_bounce_cm) exist only for runs on a watch that "
                "records them (from December 2026); earlier months are null, not zero.",
    }


def hr_zone_mix(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Time in each heart-rate zone, by period: how much of the training was easy."""
    sport = str(args.get("sport", "running"))
    types = _types(sport)
    by = str(args.get("by", "month"))
    sql = (
        "SELECT v.day, z.zone, z.seconds FROM activity_hr_zones z JOIN v_activities_included v "
        f"ON v.activity_id = z.activity_id WHERE v.activity_type IN ({_in(types)})"
    )
    params: list[Any] = [*types]
    if args.get("start"):
        sql += " AND v.day >= ?"
        params.append(_day(args["start"], "start"))
    if args.get("end"):
        sql += " AND v.day <= ?"
        params.append(_day(args["end"], "end"))
    groups: dict[str, dict[int, float]] = {}
    for r in store.query(sql, params):
        g = groups.setdefault(_bucket(r["day"], by), {})
        g[int(r["zone"])] = g.get(int(r["zone"]), 0.0) + float(r["seconds"])
    rows = []
    for key in sorted(groups):
        zones = groups[key]
        total = sum(zones.values())
        rows.append({
            "period": key, "total_minutes": _round(total / 60.0, 0),
            "minutes": {f"zone{z}": _round(zones.get(z, 0.0) / 60.0, 0) for z in range(1, 6)},
            "share_pct": {f"zone{z}": _round(100.0 * zones.get(z, 0.0) / total, 0) for z in range(1, 6)} if total else None,
            "easy_share_pct": _round(100.0 * (zones.get(1, 0.0) + zones.get(2, 0.0)) / total, 0) if total else None,
        })
    shown = rows[-MAX_ROWS:]
    return {"source": "heart-rate zones", "sport": sport, "by": by, "periods": shown,
            "truncated": len(rows) > len(shown),
            "note": "Zones are the watch's own, from the heart-rate settings it holds."}


def run_walk(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Garmin's run and walk stretches for one run, and whether they held an intended pattern."""
    r = _row(store, args.get("activity_id"), args.get("sport") or "running")
    aid = r["activity_id"]
    rows = store.query(
        "SELECT split_type, start_offset_s, duration_s, distance_m, avg_speed_mps, avg_hr FROM "
        "activity_run_walk WHERE activity_id = ? ORDER BY split_index", (aid,))
    out: dict[str, Any] = {"source": "Garmin's run/walk detection", "activity": _summary(r)}
    if not rows:
        out["pattern"] = None
        out["note"] = ("No run/walk stretches are stored for this activity: it has not been fetched yet "
                       "(press Sync), or Garmin found no run/walk pattern in it.")
        return out
    summary = runwalk_mod.summarize(rows)
    if summary is None:
        out["pattern"] = None
        out["note"] = "Fewer than two run and two walk stretches: this was not a run/walk session."
        return out
    stretches, cut = _capped(summary.pop("stretches"))
    out.update(summary, stretches=stretches, stretches_truncated=cut)
    out["reliability"] = ("Garmin judges run against walk from how the athlete moved, so at a slow running "
                          f"pace (about {units_mod.format_pace(450, basics_mod.current_units(store))} or slower) it can cut "
                          "one run into several short stretches. "
                          "Treat stretch counts and lengths as rough, and say so.")
    laps = store.scalar(
        "SELECT COUNT(*) FROM activity_laps WHERE activity_id = ? AND wkt_step_index IS NOT NULL", (aid,))
    if laps:
        out["caution"] = (
            f"The watch recorded a structured workout with {laps} laps for this run, and those laps are "
            "the truth: call activity_intervals. Garmin's run/walk detection works from the recording "
            "and can split slow running into many short stretches, so do not judge the athlete by it.")
    run_s, walk_s = args.get("run_seconds"), args.get("walk_seconds")
    if run_s and walk_s:
        out["against_intended"] = runwalk_mod.faithful(
            rows, float(run_s), float(walk_s), float(args.get("tolerance_pct", 15)) / 100.0)
    else:
        out["hint"] = ("Garmin records what was done, not what was meant. Ask the athlete what the "
                       "pattern was (or read the plan), then call again with run_seconds and walk_seconds "
                       "to see how many stretches held it.")
    return out


def run_walk_history(store, args: Mapping[str, Any]) -> dict[str, Any]:
    """Run/walk sessions over time: the pattern of each, newest last."""
    start = _day(args["start"], "start") if args.get("start") else "2000-01-01"
    end = _day(args["end"], "end") if args.get("end") else "2999-12-31"
    limit = int(args.get("limit") or 30)
    ids = store.query(
        "SELECT DISTINCT v.activity_id, v.day, v.distance_m, v.activity_name FROM v_activities_included v "
        "JOIN activity_run_walk w ON w.activity_id = v.activity_id WHERE v.day BETWEEN ? AND ? "
        "ORDER BY v.day DESC LIMIT ?", (start, end, limit))
    rows = []
    for a in ids:
        sp = store.query(
            "SELECT split_type, start_offset_s, duration_s, distance_m, avg_speed_mps, avg_hr FROM "
            "activity_run_walk WHERE activity_id = ? ORDER BY split_index", (a["activity_id"],))
        sm = runwalk_mod.summarize(sp)
        if sm is None:
            continue
        sm.pop("stretches")
        rows.append({"id": a["activity_id"], "day": a["day"], "km": _round(float(a["distance_m"] or 0) / 1000.0, 1),
                     **{k: sm[k] for k in ("pattern", "runs", "walks", "run_share_pct", "run_pace_s_per_km",
                                            "runs_near_typical_pct")},
                     "run_seconds_first_to_last_third": sm["drift"]["run_seconds"]})
    rows.reverse()
    return {"source": "Garmin's run/walk detection", "sessions": rows,
            "note": "Only runs with at least two run and two walk stretches. Run stretches that lengthen over "
                    "the weeks, with a rising run share, are the run/walk progression working."}


_OPT = {"type": "number", "minimum": 0}
TOOLS: tuple[Tool, ...] = (
    Tool("activity_detail",
         "One activity in full: totals, heart-rate zones, km splits in moving time, pacing (first half "
         "against second), efficiency, aerobic decoupling, weather, gear, route, the plan session it "
         "answered, and the context it came into (sleep, resting heart rate, recent training). With no "
         "id, the latest activity. Use first for 'how did my run go'.",
         _schema({"activity_id": _ID, "sport": _SPORT}), activity_detail),
    Tool("activity_intervals",
         "The intervals of one activity. If the watch ran a structured workout, each lap is judged "
         "against its step (planned length, target pace/heart rate/cadence, share of time on target). "
         "If not, the faster and slower stretches are read from the speed stream (how many, how long, "
         "how fast, how even). With no id, the latest activity.",
         _schema({"activity_id": _ID, "sport": _SPORT}), activity_intervals),
    Tool("interval_history",
         "Structured workouts over time, each reduced to how many laps met their target. Use for 'am I "
         "getting better at intervals' or 'how often do I hit my targets'.",
         _schema({"start": _DATE, "end": _DATE, "limit": {"type": "integer", "minimum": 1, "maximum": 25}}),
         interval_history),
    Tool("similar_activities",
         "An activity against the athlete's other activities of about the same distance: where its pace "
         "ranks, the typical pace and heart rate, and pace at the same heart rate. With no id, the "
         "latest. Use to say whether a run was good or bad for this athlete.",
         _schema({"activity_id": _ID, "sport": _SPORT, "distance_share": {"type": "number", "minimum": 0.05, "maximum": 0.5},
                  "days": {"type": "integer", "minimum": 30, "maximum": 2000}}), similar_activities),
    Tool("activity_series",
         "Sessions, km, hours, pace, heart rate, cadence, efficiency, climb and load by week, month, "
         "quarter or year for one sport. Filter by date, distance (min_km, max_km) or average heart "
         "rate (min_hr, max_hr): runs of 4-6 km at 130-145 bpm over the months show fitness at the same "
         "effort. Use for any 'how has X changed' question.",
         _schema({"sport": _SPORT, "by": _BY, "start": _DATE, "end": _DATE, "min_km": _OPT, "max_km": _OPT,
                  "min_hr": _OPT, "max_hr": _OPT}), activity_series),
    Tool("run_walk",
         "Garmin's own run and walk stretches for one run: the pattern it did (median run and walk "
         "length, share of time running, how steady, how it drifted). Give run_seconds and walk_seconds "
         "(what the athlete meant to do) to see how many stretches held that pattern. Use for 'did I "
         "keep to my 4 minutes run, 1 walk' when no workout was recorded. With no id, the latest run.",
         _schema({"activity_id": _ID, "sport": _SPORT, "run_seconds": {"type": "number", "minimum": 10},
                  "walk_seconds": {"type": "number", "minimum": 10},
                  "tolerance_pct": {"type": "number", "minimum": 5, "maximum": 50}}), run_walk),
    Tool("run_walk_history",
         "Run/walk sessions over time, each with its pattern, share of time running and how steady. Use "
         "for 'is my run/walk progressing'.",
         _schema({"start": _DATE, "end": _DATE, "limit": {"type": "integer", "minimum": 1, "maximum": 60}}),
         run_walk_history),
    Tool("hr_zone_mix",
         "Time in each heart-rate zone by period and the share that was easy (zones 1-2). Use to judge "
         "whether training is too hard or too easy.",
         _schema({"sport": _SPORT, "by": _BY, "start": _DATE, "end": _DATE}), hr_zone_mix),
)
