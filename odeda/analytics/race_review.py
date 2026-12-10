"""The post-race review: the result against the projection, then a recovery block.

The projection is not recomputed after the race: the personal bests and the load curve
now include the race itself, so a fresh forecast would predict a result it already knows.
Instead the last forecast made before race day is kept (`snapshot_projection`, called
whenever the forecast is served) and the result is held against that. A race with no
snapshot (one run before this existed) gets the result and the recovery block, and says
there was no projection kept.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any, Mapping

from .. import basics as basics_mod
from .. import units as units_mod
from . import plan as plan_mod
from . import reports as reports_mod

SETTING_PREFIX = "race_projection:"

#: The review stays on Today this long after the race: the recovery block's span, with a
#: week of slack, since the page is for the days after, not a permanent record.
REVIEW_DAYS = 21

#: A race activity covers at least this much of the race distance, so a warm-up jog on
#: race morning is not mistaken for the race.
MIN_DISTANCE_SHARE = 0.85


def snapshot_projection(store, forecast: Mapping[str, Any], today: date) -> None:
    """Keep the finish range as it stands today, for the race to be judged against.

    Overwritten on every call until race day, so what survives is the last projection
    made before the start. Race day itself is not kept: the owner may open the app after
    the finish, and that forecast would know the result.
    """
    race = forecast.get("race")
    time = forecast.get("time")
    if not race or not time:
        return
    if today >= date.fromisoformat(str(race["date"])):
        return
    adjusted = time["adjusted"]
    store.set_setting(
        f"{SETTING_PREFIX}{race['date']}",
        json.dumps(
            {
                "taken": today.isoformat(),
                "distance_m": time["distance_m"],
                "fast": adjusted["fast"],
                "central": adjusted["central"],
                "slow": adjusted["slow"],
                "basis": time.get("basis"),
            }
        ),
    )


def _projection(store, race_day: str) -> dict[str, Any] | None:
    raw = store.get_setting(f"{SETTING_PREFIX}{race_day}")
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _result(store, race: Mapping[str, Any]) -> dict[str, Any] | None:
    """The race itself: the longest run of the day that is close to the distance."""
    rows = store.query(
        "SELECT activity_id, activity_name, distance_m, duration_s, moving_time_s, avg_hr "
        "FROM v_activities_included WHERE day = ? AND activity_type = 'running' "
        "ORDER BY distance_m DESC",
        (race["date"],),
    )
    distance = race.get("distance_m")
    for row in rows:
        metres = float(row["distance_m"] or 0)
        if distance and metres < MIN_DISTANCE_SHARE * float(distance):
            continue
        seconds = float(row["duration_s"] or row["moving_time_s"] or 0)
        if seconds <= 0:
            continue
        return {
            "activity_id": str(row["activity_id"]),
            "distance_m": metres,
            "seconds": seconds,
            "pace_s_per_km": round(seconds / (metres / 1000.0), 1) if metres else None,
            "avg_hr": None if row["avg_hr"] is None else float(row["avg_hr"]),
        }
    return None


def clock(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _gap(seconds: float) -> str:
    s = int(round(abs(seconds)))
    return f"{s // 60}:{s % 60:02d}"


def verdict(seconds: float, projection: Mapping[str, Any]) -> tuple[str, float]:
    """Where the result sits against the range, and its distance from the likely time
    (negative is faster)."""
    delta = seconds - float(projection["central"])
    if seconds < float(projection["fast"]):
        return "faster", delta
    if seconds > float(projection["slow"]):
        return "slower", delta
    return "inside", delta


def recovery_block(
    distance_m: float | None, weekly_km: float | None, units: str | None = None
) -> dict[str, Any]:
    """A rule-of-thumb easy block, not a prescription.

    About a day of recovery for every 3 km raced (a half is a week, a marathon two), the
    first third of it with no running at all. After that, short easy runs on alternate
    days, sized from the owner's own recent weeks so a high-mileage runner is not handed
    a token jog and a low-mileage one is not handed a long one.
    """
    km = (distance_m or 0.0) / 1000.0
    total = max(2, round(km / 3.0))
    rest = max(1, total // 3)
    base = weekly_km if weekly_km else 20.0
    early = min(8.0, max(3.0, round(base * 0.12)))
    late = min(10.0, max(4.0, round(base * 0.18)))
    days: list[dict[str, Any]] = []
    for i in range(total):
        if i < rest:
            days.append({"offset": i + 1, "kind": "rest", "km": None,
                         "title": "Rest, or an easy walk"})
        elif (i - rest) % 2 == 0:
            run = early if i < rest + (total - rest) // 2 else late
            days.append({"offset": i + 1, "kind": "easy", "km": float(run),
                         "title": f"Easy run, {units_mod.format_km_plain(run, units)}, conversational"})
        else:
            days.append({"offset": i + 1, "kind": "off", "km": None,
                         "title": "Off, or an easy spin or swim"})
    return {
        "days": total,
        "rest_days": rest,
        "plan": days,
        "note": (
            f"A rule of thumb: about a day of easy for every {units_mod.format_km_plain(3, units)} "
            "raced, with the first days off running. Skip anything that hurts; soreness past day 3 or 4 means "
            "more rest, not less."
        ),
    }


def _recent_weekly_km(store, race_day: str) -> float | None:
    """Average running km of the four full weeks before the race week."""
    race_monday = reports_mod.week_start(race_day)
    weeks = [
        float(w["run_km"])
        for w in reports_mod.weekly_report(store, limit=60)
        if str(w["start"]) < race_monday
    ][-4:]
    return sum(weeks) / len(weeks) if weeks else None


def compute_review(store, today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    empty = {
        "race": None, "days_since": None, "result": None, "projection": None,
        "verdict": None, "delta_s": None, "lines": [], "recovery": None,
        "recovery_ends": None,
    }
    race = plan_mod.past_race(store, today)
    if race is None:
        return empty
    race_day = date.fromisoformat(race["date"])
    days_since = (today - race_day).days
    if days_since > REVIEW_DAYS:
        return empty
    result = _result(store, race)
    if result is None and days_since == 0:
        return empty  # race morning, nothing run yet: the pacing page is the page

    projection = _projection(store, race["date"])
    units = basics_mod.current_units(store)
    lines: list[str] = []
    state = delta = None
    if result is None:
        lines.append("No run close to the race distance was found on race day.")
    else:
        lines.append(
            f"Finished in {clock(result['seconds'])}"
            + (f", {clock_pace(result['pace_s_per_km'], units)}" if result["pace_s_per_km"] else "")
            + "."
        )
        if projection is None:
            lines.append("No projection was kept from before the race to compare with.")
        else:
            state, delta = verdict(result["seconds"], projection)
            span = f"{clock(projection['fast'])} to {clock(projection['slow'])}"
            ahead = "faster" if delta < 0 else "slower"
            if state == "inside":
                lines.append(
                    f"Inside the range ({span}), {_gap(delta)} {ahead} than the likely "
                    f"{clock(projection['central'])}."
                )
            elif state == "faster":
                lines.append(
                    f"Faster than the range ({span}) by {_gap(result['seconds'] - projection['fast'])}; "
                    f"the likely time was {clock(projection['central'])}."
                )
            else:
                lines.append(
                    f"Slower than the range ({span}) by {_gap(result['seconds'] - projection['slow'])}; "
                    f"the likely time was {clock(projection['central'])}."
                )

    recovery = recovery_block(race.get("distance_m"), _recent_weekly_km(store, race["date"]), units)
    return {
        "race": race,
        "days_since": days_since,
        "result": result,
        "projection": projection,
        "verdict": state,
        "delta_s": None if delta is None else round(delta, 1),
        "lines": lines,
        "recovery": recovery,
        "recovery_ends": (race_day + timedelta(days=recovery["days"])).isoformat(),
    }


def clock_pace(pace_s_per_km: float, units: str | None = None) -> str:
    return units_mod.format_pace(pace_s_per_km, units) or ""
