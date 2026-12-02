"""What a run's run and walk stretches say: the pattern, how steady it was, how it drifted.

Pure functions over the stored stretches (`activity_run_walk` rows), so each number can be
checked by hand. Nothing here knows what the athlete meant to do: `pattern` is what they
did, and `faithful` holds the stretches against an intended pattern the caller names (the
athlete's words, or a plan's), because a run with no structured workout has none recorded.
"""

from __future__ import annotations

import statistics
from typing import Any, Mapping, Sequence

#: A stretch this short is a pause or a stumble, not part of the pattern.
MIN_STRETCH_S = 10.0
#: "Held": inside this share of the intended length.
DEFAULT_TOLERANCE = 0.15
MIN_EACH = 2


def _clock(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def _pace(speed: float | None) -> float | None:
    return None if not speed or speed <= 0 else 1000.0 / speed


def _stretches(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        kind = {"RWD_RUN": "run", "RWD_WALK": "walk"}.get(str(r.get("split_type")))
        if kind is None or not r.get("duration_s") or r["duration_s"] < MIN_STRETCH_S:
            continue
        out.append({"kind": kind, "seconds": float(r["duration_s"]), "pace": _pace(r.get("avg_speed_mps")),
                    "hr": r.get("avg_hr"), "start": r.get("start_offset_s"), "metres": r.get("distance_m")})
    return out


def _med(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def summarize(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    """The pattern of a run/walk session; None when there are fewer than two of each."""
    st = _stretches(rows)
    runs = [s for s in st if s["kind"] == "run"]
    walks = [s for s in st if s["kind"] == "walk"]
    if len(runs) < MIN_EACH or len(walks) < MIN_EACH:
        return None
    run_s = statistics.median(s["seconds"] for s in runs)
    walk_s = statistics.median(s["seconds"] for s in walks)
    # The pattern is what the median stretch was, to the nearest five seconds.
    five = lambda v: int(round(v / 5.0) * 5)  # noqa: E731
    near = lambda items, mid: sum(1 for s in items if abs(s["seconds"] - mid) <= 0.2 * mid)  # noqa: E731
    run_total = sum(s["seconds"] for s in runs)
    walk_total = sum(s["seconds"] for s in walks)
    third = max(1, len(runs) // 3)
    first, last = runs[:third], runs[-third:]

    def part(items, key):
        vals = [s[key] for s in items if s[key] is not None]
        return None if not vals else round(statistics.fmean(vals), 1)

    return {
        "pattern": f"{_clock(five(run_s))} run / {_clock(five(walk_s))} walk",
        "runs": len(runs), "walks": len(walks),
        "median_run_s": round(run_s), "median_walk_s": round(walk_s),
        "run_pace_s_per_km": None if not runs else round(_med([s["pace"] for s in runs if s["pace"]]) or 0) or None,
        "walk_pace_s_per_km": None if not walks else round(_med([s["pace"] for s in walks if s["pace"]]) or 0) or None,
        "run_share_pct": round(100.0 * run_total / (run_total + walk_total)),
        "runs_near_typical_pct": round(100.0 * near(runs, run_s) / len(runs)),
        "walks_near_typical_pct": round(100.0 * near(walks, walk_s) / len(walks)),
        "drift": {
            "run_seconds": [part(first, "seconds"), part(last, "seconds")],
            "run_pace_s_per_km": [part(first, "pace"), part(last, "pace")],
            "run_hr": [part(first, "hr"), part(last, "hr")],
        },
        "stretches": [{"kind": s["kind"], "seconds": round(s["seconds"]),
                       "pace_s_per_km": None if s["pace"] is None else round(s["pace"]),
                       "hr": None if s["hr"] is None else round(s["hr"])} for s in st],
    }


def faithful(rows: Sequence[Mapping[str, Any]], run_s: float, walk_s: float,
             tolerance: float = DEFAULT_TOLERANCE) -> dict[str, Any] | None:
    """The stretches held against an intended pattern, e.g. 240 s run / 60 s walk.

    A stretch is held when its length is within `tolerance` of the intended length. The
    last stretch of a session is allowed to be short (it was cut by the end of the
    run, not by the pattern), so it is left out of the count and reported on its own.
    """
    st = _stretches(rows)
    if len(st) < 2 or run_s <= 0 or walk_s <= 0:
        return None
    body, tail = st[:-1], st[-1]
    held = {"run": 0, "walk": 0}
    total = {"run": 0, "walk": 0}
    off: list[dict[str, Any]] = []
    for i, s in enumerate(body, 1):
        want = run_s if s["kind"] == "run" else walk_s
        total[s["kind"]] += 1
        if abs(s["seconds"] - want) <= tolerance * want:
            held[s["kind"]] += 1
        else:
            off.append({"stretch": i, "kind": s["kind"], "seconds": round(s["seconds"]),
                        "intended_s": round(want), "off_by_s": round(s["seconds"] - want)})
    n = total["run"] + total["walk"]
    return {
        "intended": f"{_clock(run_s)} run / {_clock(walk_s)} walk", "tolerance_pct": round(tolerance * 100),
        "stretches_counted": n, "stretches_held": held["run"] + held["walk"],
        "held_pct": round(100.0 * (held["run"] + held["walk"]) / n) if n else None,
        "runs_held": f"{held['run']} of {total['run']}", "walks_held": f"{held['walk']} of {total['walk']}",
        "off_pattern": off[:12], "off_pattern_truncated": len(off) > 12,
        "last_stretch": {"kind": tail["kind"], "seconds": round(tail["seconds"])},
    }
