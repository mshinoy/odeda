"""A catch-up path to race day: `/api/plan/catchup` (T168, FUTURE.md section 26).

The race card says how far behind the plan the athlete is. This says what to run each week
between now and the race to be as ready as the time allows, starting from what was really run.

Rules, decided with the owner:

* **From actuals, every request.** The base is the weekly average of the last 28 days, so
  running more than the path asks lifts every later week.
* **A fixed ramp.** Weekly running kilometres grow `WEEKLY_RAMP` (+10%) a week from that base.
  A personal limit from the athlete's own history needs a long unbroken run of training, and
  there are about five consistent weeks; a fixed rule is simple to explain.
* **The long run builds on its own,** `LONG_RAMP` (+15%) a week from the longest run of the
  last 28 days, and is never asked to exceed the plan's own long run for that week.
* **Never past the plan.** A week is `min(ramp, plan)`; the plan's own taper stays as it is,
  and race week is the plan's own.
* **It moves the plan's sessions and invents none.** Each run keeps its day and title; its
  distance is scaled down to fit the week. Long runs are named as the sessions that matter
  and the "or cross" and optional ones as the cheap ones to skip.
* **Warns, never blocks.** A week-on-week rise in what was actually run over `JUMP_WARN_PCT`
  is a warning. When the ramp cannot reach the plan's weeks, that is said with the figure it
  can reach.

It returns facts and stable codes; the page words them. It is a suggestion from the data,
not coaching or medical advice (`docs/honest-limits.md`).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Sequence

from . import forecast as forecast_mod
from . import plan as plan_mod
from . import steer as steer_mod

#: Weekly running kilometres grow by this share a week.
WEEKLY_RAMP = 0.10
#: The long run grows by this share a week: steeper, because for a half marathon it matters
#: more than the weekly total, and it is capped by the plan's own long run.
LONG_RAMP = 0.15
#: A rise in actual weekly kilometres over this share is a warning (and never a block).
JUMP_WARN_PCT = 15.0
#: Below this many km a week over the last 28 days there is nothing to ramp from.
MIN_BASE_KM = 5.0
#: Days of running the base and the longest recent run are read from.
BASE_DAYS = 28
#: A difference smaller than this (km) is rounding, not a shortfall.
EPS_KM = 0.2

LABEL = "A suggestion from your own numbers, not coaching or medical advice."


def _km(metres: float | None) -> float | None:
    return None if metres is None else round(float(metres) / 1000.0, 1)


def actuals(store, today: date) -> dict[str, Any]:
    """What was really run: the last 7 and the 7 before, the 28-day weekly average, and
    the longest single run in the last 28 days. Kilometres, over `today` and the days before."""

    def run_m(lo: date, hi: date) -> float:
        return float(
            store.scalar(
                "SELECT SUM(distance_m) FROM v_activities_included "
                "WHERE activity_type = 'running' AND day BETWEEN ? AND ?",
                (lo.isoformat(), hi.isoformat()),
            )
            or 0.0
        )

    last7 = run_m(today - timedelta(days=6), today)
    prior7 = run_m(today - timedelta(days=13), today - timedelta(days=7))
    total28 = run_m(today - timedelta(days=BASE_DAYS - 1), today)
    longest = store.query(
        "SELECT day, distance_m FROM v_activities_included "
        "WHERE activity_type = 'running' AND day BETWEEN ? AND ? "
        "ORDER BY distance_m DESC LIMIT 1",
        ((today - timedelta(days=BASE_DAYS - 1)).isoformat(), today.isoformat()),
    )
    this_week = run_m(date.fromisoformat(plan_mod._monday(plan_mod.week_of(today.isoformat()))), today)
    return {
        "last7_km": last7 / 1000.0,
        "prior7_km": prior7 / 1000.0,
        "avg_weekly_km": total28 / 1000.0 / (BASE_DAYS / 7.0),
        "longest_run_km": float(longest[0]["distance_m"]) / 1000.0 if longest else 0.0,
        "longest_run_day": str(longest[0]["day"]) if longest else None,
        "this_week_km": this_week / 1000.0,
    }


def _runs(judged: Sequence[plan_mod.Judged], week: str) -> list[plan_mod.Judged]:
    return [
        j for j in judged
        if plan_mod.week_of(j.planned.day) == week and j.planned.sport == "running"
        and not j.planned.ignored
    ]


def _plan_km(item: plan_mod.Judged) -> float:
    return (plan_mod._target(item.planned) or 0.0) / 1000.0


def _is_long(item: plan_mod.Judged) -> bool:
    return item.planned.kind == "long" and not item.planned.optional


def _role(item: plan_mod.Judged) -> str:
    if _is_long(item):
        return "key"
    if item.planned.optional or item.planned.alt_cross:
        return "skippable"
    return "regular"


def _empty(today: date, status: str, race: dict[str, Any] | None, base: dict[str, Any]) -> dict[str, Any]:
    return {
        "today": today.isoformat(),
        "status": status,
        "label": LABEL,
        "race": race,
        "base": base,
        "ramp": {"weekly_pct": round(WEEKLY_RAMP * 100), "long_pct": round(LONG_RAMP * 100)},
        "weeks": [],
        "shortfall": None,
        "progress": None,
        "warnings": [],
    }


def build_catchup(
    judged: Sequence[plan_mod.Judged],
    race: dict[str, Any] | None,
    act: dict[str, Any],
    today: date,
    standing: dict[str, Any] | None = None,
    adherence_4wk: float | None = None,
    plan_peak_km: float | None = None,
) -> dict[str, Any]:
    """The path, from the plan's judged sessions, the goal race and the actuals. Pure: no
    store, so every rule can be checked by hand."""
    base_facts = {
        "avg_weekly_km": round(act["avg_weekly_km"], 1),
        "last7_km": round(act["last7_km"], 1),
        "prior7_km": round(act["prior7_km"], 1),
        "longest_run_km": round(act["longest_run_km"], 1),
        "longest_run_day": act["longest_run_day"],
    }
    if race is None or date.fromisoformat(race["date"]) < today:
        return _empty(today, "no_race", None, base_facts)
    days_to_go = (date.fromisoformat(race["date"]) - today).days
    race_out = {
        "name": race["name"], "date": race["date"], "days_to_go": days_to_go,
        "weeks_to_go": round(days_to_go / 7.0, 1),
    }

    by_week = {w["week"]: w for w in plan_mod.weekly(judged)}
    this_week = plan_mod.week_of(today.isoformat())
    race_week = plan_mod.week_of(race["date"])
    keys = sorted(k for k in by_week if this_week <= k <= race_week)
    if not any(by_week[k]["planned_km"] for k in keys):
        return _empty(today, "no_plan", race_out, base_facts)
    if act["avg_weekly_km"] < MIN_BASE_KM:
        return _empty(today, "no_base", race_out, base_facts)

    base = act["avg_weekly_km"]
    long_base = act["longest_run_km"]
    step = 0
    long_step = 0
    weeks: list[dict[str, Any]] = []
    for key in keys:
        summary = by_week[key]
        plan_km = float(summary["planned_km"])
        is_race_week = key == race_week
        is_current = key == this_week
        # The current week is judged on what is still to come; what has been run is added back.
        runs = [
            r for r in sorted(_runs(judged, key), key=lambda r: r.planned.day)
            if not is_current or date.fromisoformat(r.planned.day) >= today
        ]
        so_far = act["this_week_km"] if is_current else 0.0
        long_item = next((r for r in runs if _is_long(r)), None)
        long_plan = None if long_item is None else _plan_km(long_item)

        suggested: dict[int, float] = {}
        long_path = None
        week_budget = plan_km
        if is_race_week:
            # The plan's own taper and race: nothing to ramp, nothing to move.
            suggested = {id(r): _plan_km(r) for r in runs}
        else:
            step += 1
            week_budget = min(base * (1.0 + WEEKLY_RAMP) ** step, plan_km)
            remaining = max(week_budget - so_far, 0.0)
            if long_item is not None and long_plan is not None:
                long_step += 1
                long_path = min(long_base * (1.0 + LONG_RAMP) ** long_step, long_plan)
                if not is_current:
                    long_path = min(long_path, week_budget)
            # A race in the middle of the plan (a tune-up) and an optional day are not moved.
            fixed = [r for r in runs if r.planned.kind == "race" or r.planned.optional]
            movable = [
                r for r in runs
                if r not in fixed and not (long_path is not None and r is long_item)
            ]
            fixed_km = sum(_plan_km(r) for r in fixed if not r.planned.optional)
            movable_plan = sum(_plan_km(r) for r in movable)
            budget = max(remaining - (long_path or 0.0) - fixed_km, 0.0)
            # Never more than the plan asks of a session.
            scale = 1.0 if movable_plan <= 0 else min(budget / movable_plan, 1.0)
            for r in runs:
                if r in fixed:
                    suggested[id(r)] = _plan_km(r)
                elif long_path is not None and r is long_item:
                    suggested[id(r)] = long_path
                else:
                    suggested[id(r)] = _plan_km(r) * scale

        sessions = [
            {
                "day": r.planned.day,
                "title": r.planned.title,
                "kind": r.planned.kind,
                "role": "race" if r.planned.kind == "race" else _role(r),
                "plan_km": round(_plan_km(r), 1),
                "suggested_km": round(suggested[id(r)], 1),
            }
            for r in runs if _plan_km(r) > 0
        ]
        path_km = so_far + sum(
            suggested[id(r)] for r in runs if not r.planned.optional
        )
        weeks.append({
            "week": key,
            "start": summary["start"],
            "is_current": is_current,
            "is_race_week": is_race_week,
            "plan_km": round(plan_km, 1),
            "path_km": round(path_km, 1),
            # The ramp, not a session already missed this week, is what holds it under the plan.
            "limited": week_budget < plan_km - EPS_KM,
            "long_plan_km": None if long_plan is None else round(long_plan, 1),
            "long_path_km": None if long_path is None else round(long_path, 1),
            "run_so_far_km": round(so_far, 1) if is_current else None,
            "sessions": sessions,
        })

    build = [w for w in weeks if not w["is_race_week"]]
    shortfall = None
    if build:
        # The weeks still to come show what the ramp reaches; this week is partly already run.
        ahead = [w for w in build if not w["is_current"]] or build
        peak_week = max(ahead, key=lambda w: w["path_km"])
        plan_peak_week = max(ahead, key=lambda w: w["plan_km"])
        long_weeks = [w for w in build if w["long_path_km"] is not None]
        long_peak = max(long_weeks, key=lambda w: w["long_path_km"]) if long_weeks else None
        shortfall = {
            "reaches_plan": not any(w["limited"] for w in build),
            "limited_weeks": sum(1 for w in build if w["limited"]),
            "reachable_peak_km": peak_week["path_km"],
            "reachable_peak_week": peak_week["start"],
            "plan_peak_km": plan_peak_week["plan_km"],
            "plan_peak_week": plan_peak_week["start"],
            "plan_overall_peak_km": plan_peak_km,
            "long_run_reaches_plan": all(
                w["long_path_km"] >= (w["long_plan_km"] or 0.0) - EPS_KM for w in long_weeks
            ),
            "long_run_peak_km": None if long_peak is None else long_peak["long_path_km"],
            "long_run_peak_plan_km": None if long_peak is None else long_peak["long_plan_km"],
        }

    warnings: list[dict[str, Any]] = []
    prior7 = act["prior7_km"]
    if prior7 > 0:
        pct = (act["last7_km"] - prior7) / prior7 * 100.0
        if pct > JUMP_WARN_PCT:
            warnings.append({
                "code": "recent_jump", "last7_km": round(act["last7_km"], 1),
                "prior7_km": round(prior7, 1), "pct": round(pct, 1),
            })
    # The path is a floor from the four-week average, not a ceiling: already running past its
    # first week is said, because the path would otherwise seem to ask for less than was done.
    first_ramp = base * (1.0 + WEEKLY_RAMP)
    if build and act["last7_km"] > first_ramp + EPS_KM:
        warnings.append({
            "code": "above_path", "last7_km": round(act["last7_km"], 1),
            "path_km": round(first_ramp, 1), "pct": None, "prior7_km": None,
        })

    progress = {
        "standing": (standing or {}).get("standing", "unknown"),
        "km_done_pct": (standing or {}).get("km_done_pct"),
        "adherence_4wk": adherence_4wk,
        "base_km": round(base, 1),
        "this_week_km": round(act["this_week_km"], 1),
        "this_week_path_km": next((w["path_km"] for w in weeks if w["is_current"]), None),
        "path_peak_pct_of_plan_peak": (
            round(shortfall["reachable_peak_km"] / plan_peak_km * 100.0, 1)
            if shortfall and plan_peak_km else None
        ),
    }
    return {
        "today": today.isoformat(),
        "status": "ok",
        "label": LABEL,
        "race": race_out,
        "base": base_facts,
        "ramp": {"weekly_pct": round(WEEKLY_RAMP * 100), "long_pct": round(LONG_RAMP * 100)},
        "weeks": weeks,
        "shortfall": shortfall,
        "progress": progress,
        "warnings": warnings,
    }


def compute_catchup(store, today: date | None = None) -> dict[str, Any]:
    """`/api/plan/catchup`: read the plan, the race and the actuals, and build the path."""
    today = today or date.today()
    judged, _ = plan_mod.judge_all(store, today)
    race = plan_mod.goal_race(store, today)
    km_pct = forecast_mod.recent_km_done_pct(store, judged, today)
    return build_catchup(
        judged,
        race,
        actuals(store, today),
        today,
        standing={"standing": steer_mod.standing(km_pct), "km_done_pct": km_pct},
        adherence_4wk=plan_mod.rolling_adherence(plan_mod.weekly(judged)),
        plan_peak_km=plan_mod.targets(judged, store)["peak_weekly_km"],
    )
