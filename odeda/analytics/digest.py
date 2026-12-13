"""The weekly digest: last week against the plan, in a few lines.

One finished Monday-to-Sunday week, never the one in progress: a half week reads as a
failure it is not. The lines are built here, not in the UI, so the page, the CLI and any
later push (email, notification) say the same thing.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .. import basics as basics_mod
from .. import units as units_mod
from . import body as body_mod
from . import plan as plan_mod
from . import reports as reports_mod

# A change smaller than this on the scale is day-to-day water, not a trend.
WEIGHT_NOISE_KG = 0.2

_VERDICT_WORDS = {
    "done": "done",
    "short": "short",
    "missed": "missed",
    "substituted": "swapped for another session",
}


def last_full_week(today: date) -> tuple[str, str]:
    """Monday and Sunday of the most recent week that has ended before `today`."""
    this_monday = today - timedelta(days=today.isoweekday() - 1)
    monday = this_monday - timedelta(days=7)
    return monday.isoformat(), (monday + timedelta(days=6)).isoformat()


def _weight_change(store, monday: str, sunday: str) -> dict[str, Any] | None:
    """Average of the week against the average of the week before, so one wet morning
    does not make a story. Needs a reading in both weeks."""
    prev_monday = (date.fromisoformat(monday) - timedelta(days=7)).isoformat()
    prev_sunday = (date.fromisoformat(monday) - timedelta(days=1)).isoformat()
    now = body_mod.weigh_ins(store, monday, sunday)
    before = body_mod.weigh_ins(store, prev_monday, prev_sunday)
    if not now or not before:
        return None
    avg_now = sum(float(r["weight_kg"]) for r in now) / len(now)
    avg_before = sum(float(r["weight_kg"]) for r in before) / len(before)
    return {
        "avg_kg": round(avg_now, 1),
        "change_kg": round(avg_now - avg_before, 1),
        "weigh_ins": len(now),
    }


def _weight(kg: float, units=None) -> str:
    """A weight given in kilograms, in the unit chosen: "74.4 kg", "164.0 lb"."""
    return f"{units_mod.kg_to_unit(float(kg), units):.1f} {units_mod.weight_unit(units)}"


def _km(value: float, units: str | None = None) -> str:
    """A distance given in km as a bare number in the unit in force ("12.3")."""
    value = units_mod.km_to_unit(value, units)
    return f"{value:.1f}".rstrip("0").rstrip(".") if round(value, 1) % 1 else f"{value:.0f}"


def compute_digest(store, today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    monday, sunday = last_full_week(today)
    week = reports_mod.iso_week_key(monday)

    judged, _ = plan_mod.judge_all(store, today)
    plan_week = next((w for w in plan_mod.weekly(judged) if w["week"] == week), None)
    sessions = [j for j in judged if plan_mod.week_of(j.planned.day) == week]
    report = next((w for w in reports_mod.weekly_report(store, limit=60) if w["week"] == week), None)
    weight = _weight_change(store, monday, sunday)

    run_km = float(report["run_km"]) if report else 0.0
    hours = float(report["hours"]) if report else 0.0
    n_sessions = int(report["sessions"]) if report else 0

    units = basics_mod.current_units(store)
    unit = units_mod.distance_unit(units)
    lines: list[str] = []
    if plan_week and plan_week["planned_km"]:
        planned = float(plan_week["planned_km"])
        pct = round(100.0 * run_km / planned)
        lines.append(
            f"Ran {_km(run_km, units)} of {_km(planned, units)} planned {unit} ({pct}%), "
            f"{plan_week['sessions_done']} of {plan_week['sessions_planned']} sessions done."
        )
    elif n_sessions:
        lines.append(f"Ran {_km(run_km, units)} {unit} across {n_sessions} sessions, {hours:.1f} h in all.")
    else:
        lines.append("No training logged.")

    long_run = next((s for s in sessions if s.planned.kind in ("long", "race")), None)
    if long_run is not None and long_run.verdict in _VERDICT_WORDS:
        lines.append(f"Long run: {_VERDICT_WORDS[long_run.verdict]}.")

    other_missed = [
        s for s in sessions
        if s.verdict == "missed" and s.counts and s is not long_run
    ]
    if other_missed:
        names = ", ".join(s.planned.title.strip() for s in other_missed[:3])
        lines.append(f"Missed: {names}.")

    # What the day-by-day list on Today cannot say: the body, not the sessions.
    notes: list[str] = []
    if weight is not None:
        delta = weight["change_kg"]
        if abs(delta) < WEIGHT_NOISE_KG:
            notes.append(f"Weight steady at {_weight(weight['avg_kg'], units)} (weekly average).")
        else:
            word = "down" if delta < 0 else "up"
            notes.append(
                f"Weight {word} {_weight(abs(delta), units)} to "
                f"{_weight(weight['avg_kg'], units)} (weekly average)."
            )

    if report and report.get("hrv") is not None and report.get("rhr") is not None:
        notes.append(f"Resting HR {report['rhr']:.0f}, HRV {report['hrv']:.0f}.")
    lines.extend(notes)

    return {
        "week": week,
        "start": monday,
        "end": sunday,
        "lines": lines,
        "notes": notes,
        "run_km": round(run_km, 1),
        "planned_km": plan_week["planned_km"] if plan_week else None,
        "sessions": n_sessions,
        "weight": weight,
    }
