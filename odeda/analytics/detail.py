"""One activity in detail: splits, intervals, and how a structured workout was followed.

The activity page shows all of this; the assistant needs the same facts as finished numbers.
Everything here is plain arithmetic over what the watch recorded, so the page and the
assistant cannot disagree.

* **Km splits** in moving time (a red light does not slow a kilometre).
* **Laps against the workout.** When the watch ran a structured workout, each lap is held
  against its step: the planned time or distance, and the target range (pace, heart rate or
  cadence), as an average and as a share of time inside the range. This is the port of the
  page's `adherence.ts`, and the two use the same slack.
* **Efforts found in the stream.** A run with no structured workout (a run/walk the owner
  did by feel, a club session) has no laps to read. The speed stream is split into a faster
  and a slower kind of stretch instead, and described: how many, how long, how fast, how even.
  That is a description of what happened, not a judgement against a plan nobody recorded.
"""

from __future__ import annotations

import statistics
from typing import Any, Mapping, Sequence

from .. import units as units_mod
from . import performance as perf

#: Below this speed between two samples the athlete was standing, not moving: a traffic light,
#: a drink stop, or a watch that paused and resumed somewhere else.
STANDING_MPS = 0.5

#: Planned time is held within 5 s or 2 %, distance within 20 m or 2 %.
TIME_SLACK_S = 5.0
DISTANCE_SLACK_M = 20.0
SLACK_SHARE = 0.02

#: Efforts found in a stream: a stretch shorter than this is noise, not an effort or a rest.
MIN_STRETCH_S = 20.0
#: The two speed groups must sit this far apart (m/s) for the run to count as having efforts.
MIN_SPEED_GAP_MPS = 0.45


# ---------------------------------------------------------------------------
# Km splits
# ---------------------------------------------------------------------------


def km_splits(
    samples: Sequence[Mapping[str, Any]], split_m: float = 1000.0, units=None
) -> list[dict[str, Any]]:
    """Per-kilometre splits from a sample stream, in **moving** time.

    A kilometre's time is the time spent moving through it, as the page's own moving time is.
    Counting every second between the kilometre marks put a red light, a stop for water, or a
    28-minute pause where the watch resumed elsewhere into whichever kilometre it fell in,
    and a ride's kilometre read as 5 km/h.
    """
    if len(samples) < 2:
        return []
    out: list[dict[str, Any]] = []
    target = split_m
    moving_s = 0.0
    prev_t: float | None = None
    prev_d: float | None = None
    hr_bucket: list[float] = []
    for s in samples:
        if s.get("hr") is not None:
            hr_bucket.append(float(s["hr"]))
        d = s.get("distance_m")
        if d is None:
            continue
        t = float(s["elapsed_s"])
        if prev_t is not None and prev_d is not None:
            dt = t - prev_t
            if dt > 0 and (float(d) - prev_d) / dt >= STANDING_MPS:
                moving_s += dt
        prev_t, prev_d = t, float(d)
        if float(d) >= target:
            out.append(
                {
                    "km": int(target / 1000),
                    "seconds": round(moving_s, 1),
                    "pace": perf.pace_str(moving_s / (split_m / 1000.0), units) if moving_s > 0 else None,
                    "avg_hr": round(sum(hr_bucket) / len(hr_bucket), 1) if hr_bucket else None,
                }
            )
            moving_s = 0.0
            hr_bucket = []
            target += split_m
    return out


# ---------------------------------------------------------------------------
# Laps against the workout the watch ran
# ---------------------------------------------------------------------------


def is_repeat(step: Mapping[str, Any]) -> bool:
    """A step that repeats others: it has no time or target of its own."""
    return str(step.get("duration_type") or "").startswith("REPEAT")


def _range(step: Mapping[str, Any]) -> tuple[float, float] | None:
    low, high = step.get("target_low"), step.get("target_high")
    if low is None or high is None or high <= 0 or high < low:
        return None
    return float(low), float(high)


def _clock(seconds: float) -> str:
    seconds = int(round(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def target_text(step: Mapping[str, Any], units=None) -> str | None:
    kind = step.get("target_type")
    if not kind or kind == "OPEN":
        return None
    rng = _range(step)
    if kind == "SPEED" and rng:
        unit = units_mod.pace_unit(units)
        fast = _clock(units_mod.pace_to_unit(1000 / rng[1], units))
        # A zero low bound means "no slower limit".
        if rng[0] <= 0:
            return f"faster than {fast} {unit}"
        return f"{fast}-{_clock(units_mod.pace_to_unit(1000 / rng[0], units))} {unit}"
    if kind == "CADENCE" and rng:
        return f"{round(rng[0])}-{round(rng[1])} spm"
    if kind == "HEART_RATE":
        if rng:
            return f"{round(rng[0])}-{round(rng[1])} bpm"
        if step.get("target_value"):
            return f"zone {round(step['target_value'])}"
    return None


def planned_text(step: Mapping[str, Any], units=None) -> str | None:
    value = step.get("duration_value")
    if value is None:
        return None
    if step.get("duration_type") == "TIME":
        return _clock(value)
    if step.get("duration_type") == "DISTANCE":
        # A set distance is metres for someone who reads kilometres, a fraction of a mile otherwise.
        if units_mod.distance_unit(units) == "mi":
            return f"{units_mod.metres_to_unit(value, units):.2f} mi"
        return f"{round(value)} m"
    return None


def planned_count(steps: Sequence[Mapping[str, Any]], step_index: int) -> int:
    """How many times the plan meant a step to be run: once, times every repeat over it.

    Garmin's REPEAT step goes back to `duration_value`, `target_value` times.
    """
    count = 1
    for s in steps:
        if not is_repeat(s) or s.get("duration_value") is None or not s.get("target_value"):
            continue
        if s["duration_value"] <= step_index < s["step_index"]:
            count *= int(s["target_value"])
    return count


def _held_plan(step: Mapping[str, Any], duration_s: float, distance_m: float | None) -> bool | None:
    goal = step.get("duration_value")
    if goal is None or goal <= 0:
        return None
    if step.get("duration_type") == "TIME":
        return abs(duration_s - goal) <= max(TIME_SLACK_S, goal * SLACK_SHARE)
    if step.get("duration_type") == "DISTANCE" and distance_m is not None:
        return abs(distance_m - goal) <= max(DISTANCE_SLACK_M, goal * SLACK_SHARE)
    return None


def _average(kind: str, lap: Mapping[str, Any]) -> float | None:
    if kind == "SPEED":
        d, t = lap.get("distance_m"), lap.get("duration_s")
        return float(d) / float(t) if d and t else None
    if kind == "HEART_RATE":
        return lap.get("avg_hr")
    if kind == "CADENCE":
        return lap.get("avg_cadence_spm")
    return None


def _verdict(kind: str, rng: tuple[float, float], avg: float, units=None) -> tuple[str, str]:
    if rng[0] <= avg <= rng[1]:
        return "in", "on target"
    side = "low" if avg < rng[0] else "high"
    if kind == "SPEED":
        edge = rng[0] if side == "low" else rng[1]
        off = units_mod.pace_to_unit(abs(1000 / avg - 1000 / edge), units)
        return side, f"{_clock(off)} {units_mod.pace_unit(units)} {'slow' if side == 'low' else 'fast'}"
    off = round(rng[0] - avg if side == "low" else avg - rng[1])
    return side, f"{off} {'spm' if kind == 'CADENCE' else 'bpm'} {side}"


def _value_at(kind: str, row: Mapping[str, Any]) -> float | None:
    if kind == "SPEED":
        return row.get("speed_mps")
    if kind == "HEART_RATE":
        return row.get("hr")
    if kind == "CADENCE":
        # The stream stores running cadence per leg (about 85); targets are steps per minute.
        c = row.get("cadence_spm")
        return None if c is None else c * 2
    return None


def _in_range_share(
    kind: str, rng: tuple[float, float], lap: Mapping[str, Any], samples: Sequence[Mapping[str, Any]]
) -> int | None:
    """Time-weighted share of the lap inside the target range; None without stream values."""
    start = lap.get("start_offset_s")
    if start is None or not lap.get("duration_s"):
        return None
    end = start + lap["duration_s"]
    inside = total = 0.0
    for i in range(len(samples) - 1):
        a = float(samples[i]["elapsed_s"])
        if a < start:
            continue
        if a >= end:
            break
        dt = min(float(samples[i + 1]["elapsed_s"]), end) - a
        v = _value_at(kind, samples[i])
        if v is None or dt <= 0:
            continue
        total += dt
        if rng[0] <= v <= rng[1]:
            inside += dt
    return round(100 * inside / total) if total > 0 else None


_ON = {"SPEED": "pace", "HEART_RATE": "heart rate", "CADENCE": "cadence"}


def judge_laps(
    laps: Sequence[Mapping[str, Any]],
    steps: Sequence[Mapping[str, Any]],
    samples: Sequence[Mapping[str, Any]],
    units=None,
) -> list[dict[str, Any]]:
    """Each lap held against the workout step it belonged to."""
    by_step = {s["step_index"]: s for s in steps if not is_repeat(s)}
    out = []
    for lap in laps:
        step = by_step.get(lap.get("wkt_step_index"))
        row: dict[str, Any] = {
            "lap": lap["lap_index"],
            "intensity": lap.get("intensity"),
            "seconds": round(lap["duration_s"]) if lap.get("duration_s") is not None else None,
            "metres": round(lap["distance_m"]) if lap.get("distance_m") is not None else None,
            "pace": perf.pace_str(lap["duration_s"] / (lap["distance_m"] / 1000), units)
            if lap.get("duration_s") and lap.get("distance_m") else None,
            "avg_hr": None if lap.get("avg_hr") is None else round(lap["avg_hr"]),
        }
        # From a watch that records power and form; absent otherwise, never zero.
        if lap.get("avg_power_w") is not None:
            row["avg_power_w"] = round(lap["avg_power_w"])
        if lap.get("gct_ms") is not None:
            row["ground_contact_ms"] = round(lap["gct_ms"])
        if step is not None:
            kind = str(step.get("target_type") or "")
            rng = _range(step)
            avg = _average(kind, lap) if rng else None
            side, text = _verdict(kind, rng, avg, units) if rng and avg is not None else (None, None)
            target = target_text(step, units)
            row.update(
                {
                    "planned": planned_text(step, units),
                    "target": target,
                    "target_on": _ON.get(kind) if target else None,
                    "held_planned_length": _held_plan(step, float(lap.get("duration_s") or 0), lap.get("distance_m")),
                    "against_target": text,
                    "side": side,
                    "in_range_pct": _in_range_share(kind, rng, lap, samples) if rng else None,
                }
            )
        out.append(row)
    return out


def adherence_summary(judged: Sequence[Mapping[str, Any]], steps: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """How the whole workout went: laps with a target, how many were on it, planned length held."""
    targeted = [j for j in judged if j.get("side") is not None]
    on = [j for j in targeted if j["side"] == "in"]
    held = [j for j in judged if j.get("held_planned_length") is not None]
    ranges = [j["in_range_pct"] for j in judged if j.get("in_range_pct") is not None]
    planned_reps = sum(
        planned_count(steps, s["step_index"]) for s in steps if not is_repeat(s) and s.get("intensity") in ("ACTIVE", "INTERVAL")
    )
    hard_power = [j["avg_power_w"] for j in judged
                  if j.get("intensity") in ("ACTIVE", "INTERVAL") and j.get("avg_power_w")]
    power = {}
    if len(hard_power) >= 2:
        power = {
            "hard_lap_power_w": round(statistics.fmean(hard_power)),
            "hard_lap_power_first_to_last_pct": round(100.0 * (hard_power[-1] - hard_power[0]) / hard_power[0], 1),
        }
    return {
        **power,
        "laps": len(judged),
        "laps_with_target": len(targeted),
        "laps_on_target": len(on),
        "too_slow_or_low": sum(1 for j in targeted if j["side"] == "low"),
        "too_fast_or_high": sum(1 for j in targeted if j["side"] == "high"),
        "laps_with_planned_length": len(held),
        "laps_held_planned_length": sum(1 for j in held if j["held_planned_length"]),
        "avg_time_in_range_pct": round(statistics.fmean(ranges)) if ranges else None,
        "planned_hard_reps": planned_reps or None,
        "hard_laps_run": sum(1 for j in judged if j.get("intensity") in ("ACTIVE", "INTERVAL")),
    }


# ---------------------------------------------------------------------------
# Efforts found in the stream
# ---------------------------------------------------------------------------


def _speeds(samples: Sequence[Mapping[str, Any]]) -> list[tuple[float, float, float | None, float | None]]:
    """(time, speed, hr, distance) per sample, speed from distance when the stream has none."""
    out = []
    prev_t = prev_d = None
    for s in samples:
        t = float(s["elapsed_s"])
        d = s.get("distance_m")
        v = s.get("speed_mps")
        if v is None and d is not None and prev_t is not None and prev_d is not None and t > prev_t:
            v = (float(d) - prev_d) / (t - prev_t)
        if d is not None:
            prev_t, prev_d = t, float(d)
        if v is not None:
            out.append((t, float(v), s.get("hr"), None if d is None else float(d)))
    return out


def _smooth(values: list[float], width: int = 3) -> list[float]:
    half = width // 2
    return [statistics.fmean(values[max(0, i - half): i + half + 1]) for i in range(len(values))]


def _threshold(speeds: list[float]) -> float | None:
    """Split speeds into a slower and a faster group (two-means); None when they do not part."""
    moving = [v for v in speeds if v >= 0.3]
    if len(moving) < 12:
        return None
    low, high = min(moving), max(moving)
    for _ in range(25):
        mid = (low + high) / 2
        a = [v for v in moving if v < mid]
        b = [v for v in moving if v >= mid]
        if not a or not b:
            return None
        new_low, new_high = statistics.fmean(a), statistics.fmean(b)
        if abs(new_low - low) < 1e-6 and abs(new_high - high) < 1e-6:
            break
        low, high = new_low, new_high
    return (low + high) / 2 if high - low >= MIN_SPEED_GAP_MPS else None


def find_efforts(samples: Sequence[Mapping[str, Any]], units=None) -> dict[str, Any]:
    """Describe the faster and slower stretches of a run from its speed stream.

    `has_efforts` is False when the run was steady (or the stream too thin to tell). It does
    not know what was intended: a 4-minute run / 1-minute walk shows as faster stretches of
    about four minutes and slower ones of about one, and the reader compares that with the
    intent. Stretches under 20 s are folded into their neighbours.
    """
    rows = _speeds(samples)
    if len(rows) < 12:
        return {"has_efforts": False, "why": "the recording is too short or has no speed"}
    times = [r[0] for r in rows]
    speeds = _smooth([r[1] for r in rows])
    cut = _threshold(speeds)
    if cut is None:
        return {"has_efforts": False, "why": "the speed stays in one band, so this was a steady run"}

    # Label each sample, then close the labelled runs into stretches.
    labels = [v >= cut for v in speeds]
    stretches: list[dict[str, Any]] = []
    start = 0
    for i in range(1, len(rows) + 1):
        if i == len(rows) or labels[i] != labels[start]:
            stretches.append({"fast": labels[start], "i0": start, "i1": i - 1})
            start = i
    # Fold short stretches into the one before (or after, for the first).
    merged: list[dict[str, Any]] = []
    for st in stretches:
        length = times[st["i1"]] - times[st["i0"]]
        if length < MIN_STRETCH_S and merged:
            merged[-1]["i1"] = st["i1"]
        else:
            merged.append(dict(st))
    again: list[dict[str, Any]] = []
    for st in merged:
        if again and again[-1]["fast"] == st["fast"]:
            again[-1]["i1"] = st["i1"]
        else:
            again.append(st)

    out: list[dict[str, Any]] = []
    for st in again:
        i0, i1 = st["i0"], st["i1"]
        dur = times[i1] - times[i0]
        d0, d1 = rows[i0][3], rows[i1][3]
        metres = None if d0 is None or d1 is None else d1 - d0
        hrs = [r[2] for r in rows[i0:i1 + 1] if r[2] is not None]
        out.append(
            {
                "kind": "fast" if st["fast"] else "slow",
                "start_s": round(times[i0]),
                "seconds": round(dur),
                "metres": None if metres is None else round(metres),
                "pace": perf.pace_str(dur / (metres / 1000), units) if metres and metres > 20 else None,
                "avg_hr": round(statistics.fmean(hrs)) if hrs else None,
            }
        )

    fast = [s for s in out if s["kind"] == "fast"]
    slow = [s for s in out if s["kind"] == "slow"]
    if len(fast) < 2 or not slow:
        return {"has_efforts": False, "why": "no repeating faster and slower stretches"}

    def _spread(values: list[float]) -> float | None:
        return round(statistics.pstdev(values) / statistics.fmean(values), 2) if len(values) > 1 else None

    fast_s = [s["seconds"] for s in fast]
    slow_s = [s["seconds"] for s in slow]
    fast_pace = [s["seconds"] / (s["metres"] / 1000) for s in fast if s["metres"] and s["metres"] > 20]
    typical = statistics.median(fast_s)
    near = sum(1 for v in fast_s if abs(v - typical) <= 0.2 * typical)
    return {
        "has_efforts": True,
        "threshold_pace": perf.pace_str(1000 / cut, units),
        "fast_count": len(fast),
        "slow_count": len(slow),
        "fast_seconds_in_order": fast_s[:60],
        "slow_seconds_in_order": slow_s[:60],
        "longest_fast_seconds": max(fast_s),
        "typical_fast_seconds": round(typical),
        "fast_stretches_within_20pct_of_typical": near,
        "typical_slow_seconds": round(statistics.median(slow_s)),
        "fast_length_spread": _spread(fast_s),
        "typical_fast_pace": perf.pace_str(statistics.median(fast_pace), units) if fast_pace else None,
        "fast_pace_spread": _spread(fast_pace),
        "stretches": out,
    }


def running_summary(row: dict[str, Any] | None, store, activity_id: str) -> dict[str, Any] | None:
    """What the watch recorded about a run's power and form, for the activity page.

    `row` is the stored `activity_running_summary` row (None when the watch recorded none).
    Stamina is read from the stream, which is where the watch keeps it; it is None when
    the run has no stamina column. Returns None when there is nothing to show at all.
    """
    stamina = [
        float(r["stamina_pct"]) for r in store.query(
            "SELECT stamina_pct FROM activity_samples WHERE activity_id = ? "
            "AND stamina_pct IS NOT NULL ORDER BY elapsed_s", (activity_id,))
    ]
    if row is None and not stamina:
        return None
    row = row or {}
    act = store.query(
        "SELECT moving_time_s, distance_m FROM v_activities_included WHERE activity_id = ?", (activity_id,))
    work = work_per_km_kj(row.get("avg_power_w"), act[0]["moving_time_s"] if act else None,
                          act[0]["distance_m"] if act else None)
    vs, peers = work_vs_typical(store, activity_id, work)
    dyn = store.query(
        "SELECT elapsed_s, gct_ms, vert_osc_cm, vert_ratio, stride_cm, power_w FROM activity_samples "
        "WHERE activity_id = ? AND gct_ms IS NOT NULL ORDER BY elapsed_s", (activity_id,))
    zones = [row.get(f"power_z{n}_s") for n in range(1, 6)]
    return {
        "avg_power_w": row.get("avg_power_w"),
        "norm_power_w": row.get("norm_power_w"),
        "max_power_w": row.get("max_power_w"),
        "gct_ms": row.get("gct_ms"),
        "vert_osc_cm": row.get("vert_osc_cm"),
        "vert_ratio": row.get("vert_ratio"),
        "stride_cm": row.get("stride_cm"),
        "gap_mps": row.get("gap_mps"),
        "training_load": row.get("training_load"),
        "te_label": row.get("te_label"),
        "bb_change": row.get("bb_change"),
        "power_zone_s": zones if any(z is not None for z in zones) else None,
        "stamina_start_pct": stamina[0] if stamina else None,
        "stamina_end_pct": stamina[-1] if stamina else None,
        "stamina_min_pct": min(stamina) if stamina else None,
        "work_kj_per_km": None if work is None else round(work, 2),
        "work_vs_typical_pct": vs,
        "work_peers": peers,
        "form_fade": form_fade([dict(r) for r in dyn]),
    }


#: The form measures compared first half against second half, with their unit labels.
_FADE_MEASURES = (
    ("gct_ms", "Ground contact", "ms"),
    ("vert_osc_cm", "Bounce", "cm"),
    ("vert_ratio", "Bounce per stride", "%"),
    ("stride_cm", "Stride", "cm"),
    ("power_w", "Power", "W"),
)
MIN_RUNNING_SAMPLES = 40


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    mid = len(ordered) // 2
    return ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2.0


def form_fade(samples: list[dict[str, Any]]) -> list[dict[str, Any]] | None:
    """How running form changed from the first half of the running to the second.

    Only samples where the watch measured ground contact count as running, so the walk
    breaks of a run/walk session do not drag the numbers; the halves are by running
    time, not by clock. Medians, so a dropout does not move them. None when the run has
    too few running samples to say anything (under `MIN_RUNNING_SAMPLES`).
    """
    run = [s for s in samples if s.get("gct_ms") is not None]
    if len(run) < MIN_RUNNING_SAMPLES:
        return None
    half = len(run) // 2
    out = []
    for key, label, unit in _FADE_MEASURES:
        first = [float(s[key]) for s in run[:half] if s.get(key) is not None and (key != "power_w" or s[key] > 0)]
        second = [float(s[key]) for s in run[half:] if s.get(key) is not None and (key != "power_w" or s[key] > 0)]
        if len(first) < MIN_RUNNING_SAMPLES // 2 or len(second) < MIN_RUNNING_SAMPLES // 2:
            continue
        a, b = _median(first), _median(second)
        out.append({"measure": key, "label": label, "unit": unit, "first_half": round(a, 2),
                    "second_half": round(b, 2),
                    "change_pct": round(100.0 * (b - a) / a, 1) if a else None})
    return out or None


def work_per_km_kj(avg_power_w: float | None, moving_s: float | None, distance_m: float | None) -> float | None:
    """Energy the legs delivered per kilometre, from average power: kJ per km. Lower for
    the same course is more economical. Includes any walking, as the averages do."""
    if not avg_power_w or not moving_s or not distance_m or distance_m < 1000:
        return None
    return float(avg_power_w) * float(moving_s) / (float(distance_m) / 1000.0) / 1000.0


def work_vs_typical(store, activity_id: str, work: float | None, min_peers: int = 3) -> tuple[float | None, int]:
    """This run's kJ per km against the median of the athlete's other runs with power.
    Returns (percent above the typical, number of other runs); None until `min_peers`."""
    if work is None:
        return None, 0
    peers = []
    for r in store.query(
        "SELECT s.avg_power_w, a.moving_time_s, a.distance_m FROM activity_running_summary s "
        "JOIN v_activities_included a ON a.activity_id = s.activity_id "
        "WHERE a.activity_type IN ('running', 'treadmill_running', 'trail_running') "
        "AND s.activity_id != ? AND s.avg_power_w IS NOT NULL", (activity_id,),
    ):
        w = work_per_km_kj(r["avg_power_w"], r["moving_time_s"], r["distance_m"])
        if w:
            peers.append(w)
    if len(peers) < min_peers:
        return None, len(peers)
    typical = _median(peers)
    return round(100.0 * (work - typical) / typical, 1), len(peers)
