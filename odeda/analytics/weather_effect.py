"""What heat does to your pace and heart rate, from your own runs.

Every outdoor run has its weather stored (`activity_weather`). This sets pace and heart
rate against the temperature and the dew point and says, in seconds per kilometre per
degree, what the owner's own data shows, instead of a textbook rule. It then uses that to
put each warm run on a cool-day footing, so a hot week is not read as a fitness drop.

**Honest about what it is.** It is a regression across runs, not an experiment. Runs differ
in more than weather: how hard the owner meant to go, the route, the day. Two things are
controlled for because they matter most and are cheap to control: how long the run was
(longer is slower) and when it was (fitness drifts over months, and the hot months are not
the cool ones). Everything else is noise, which is why the slope comes with its standard
error and nothing is claimed unless there is enough data to show an effect: enough runs, a
wide enough range of weather, and a slope clearly away from zero.
"""

from __future__ import annotations

import math
import statistics
from datetime import date
from typing import Any, Sequence

from .. import basics as basics_mod
from .. import units as units_mod

#: Runs shorter than this say little about pace: warm-ups, the first km of something else.
MIN_RUN_KM = 3.0
#: Fewest runs, and the narrowest spread of weather, from which a slope is worth quoting.
MIN_RUNS = 20
MIN_SPREAD_C = 8.0
#: A slope counts as an effect when it is at least this many standard errors from zero.
MIN_T = 2.0
#: "A cool day": adjusted paces are what the run would have been at this temperature, and
#: a run cooler than this is left as it was rather than flattered.
REFERENCE_C = 15.0

#: The temperature bands the table sums up, low edge inclusive.
BANDS = ((None, 20.0), (20.0, 26.0), (26.0, 32.0), (32.0, None))


def band_label(lo: float | None, hi: float | None, units=None) -> str:
    """A band given by its Celsius edges, worded in the temperature unit chosen."""
    unit = units_mod.temperature_unit(units)

    def edge(celsius: float) -> str:
        return f"{units_mod.round_half_up(units_mod.celsius_to_unit(celsius, units))}"

    if lo is None:
        return f"under {edge(hi)} {unit}"
    if hi is None:
        return f"{edge(lo)} {unit} and over"
    return f"{edge(lo)} to {edge(hi)} {unit}"


def _inverse(matrix: list[list[float]]) -> list[list[float]] | None:
    """Gauss-Jordan inverse of a small square matrix; None when it is singular."""
    n = len(matrix)
    a = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            return None
        a[col], a[pivot] = a[pivot], a[col]
        scale = a[col][col]
        a[col] = [v / scale for v in a[col]]
        for r in range(n):
            if r != col:
                factor = a[r][col]
                a[r] = [v - factor * w for v, w in zip(a[r], a[col])]
    return [row[n:] for row in a]


def ols(x: Sequence[Sequence[float]], y: Sequence[float]) -> tuple[list[float], list[float]] | None:
    """Ordinary least squares: coefficients and their standard errors, or None when the
    columns cannot be told apart or there are no spare degrees of freedom."""
    n, k = len(x), len(x[0])
    if n <= k:
        return None
    xtx = [[sum(row[a] * row[b] for row in x) for b in range(k)] for a in range(k)]
    inv = _inverse(xtx)
    if inv is None:
        return None
    xty = [sum(row[a] * v for row, v in zip(x, y)) for a in range(k)]
    beta = [sum(inv[a][b] * xty[b] for b in range(k)) for a in range(k)]
    resid = [v - sum(c * r for c, r in zip(beta, row)) for row, v in zip(x, y)]
    sigma2 = sum(e * e for e in resid) / (n - k)
    se = [math.sqrt(max(sigma2 * inv[a][a], 0.0)) for a in range(k)]
    return beta, se


def fit_slope(
    runs: Sequence[dict[str, Any]], response: str, driver: str
) -> dict[str, Any]:
    """How `response` changes per unit of `driver`, with run length and time as controls.

    `usable` is true only when the data can carry the claim; otherwise `reason` says what
    is missing, in words the page can show.
    """
    rows = [r for r in runs if r.get(response) is not None and r.get(driver) is not None]
    out: dict[str, Any] = {"n": len(rows), "slope": None, "se": None, "t": None,
                           "usable": False, "reason": None}
    if len(rows) < MIN_RUNS:
        out["reason"] = f"Needs at least {MIN_RUNS} runs with weather; there are {len(rows)}."
        return out
    values = [float(r[driver]) for r in rows]
    if max(values) - min(values) < MIN_SPREAD_C:
        out["reason"] = (
            f"The weather barely varied ({min(values):.0f} to {max(values):.0f}), "
            "so there is nothing to compare."
        )
        return out
    first = min(r["ordinal"] for r in rows)
    columns = [
        [1.0] * len(rows),
        [float(r[driver]) for r in rows],
        [math.log(r["km"]) for r in rows],
        [(r["ordinal"] - first) / 365.25 for r in rows],
    ]
    # A control that never varies (every run the same length) is the intercept again and
    # would make the fit singular; leave it out rather than give up.
    kept = [columns[0], columns[1]] + [c for c in columns[2:] if max(c) - min(c) > 1e-9]
    x = [list(row) for row in zip(*kept)]
    fit = ols(x, [float(r[response]) for r in rows])
    if fit is None:
        out["reason"] = "The runs could not be told apart enough to fit."
        return out
    beta, se = fit
    out["slope"], out["se"] = beta[1], se[1]
    out["t"] = beta[1] / se[1] if se[1] > 0 else None
    out["usable"] = out["t"] is not None and abs(out["t"]) >= MIN_T
    if not out["usable"]:
        out["reason"] = "The effect is too small, against the run-to-run noise, to be sure of."
    return out


def load_runs(store) -> list[dict[str, Any]]:
    rows = store.query(
        "SELECT a.activity_id, a.day, a.distance_m, a.moving_time_s, a.avg_hr, "
        "       w.temp_c, w.dew_point_c "
        "FROM activity_weather w JOIN v_activities_included a USING (activity_id) "
        "WHERE a.activity_type = 'running' AND a.distance_m >= ? AND a.moving_time_s > 0 "
        "ORDER BY a.day",
        (MIN_RUN_KM * 1000.0,),
    )
    out = []
    for r in rows:
        km = float(r["distance_m"]) / 1000.0
        out.append(
            {
                "activity_id": str(r["activity_id"]),
                "day": str(r["day"]),
                "ordinal": date.fromisoformat(str(r["day"])).toordinal(),
                "km": km,
                "pace": float(r["moving_time_s"]) / km,
                "hr": None if r["avg_hr"] is None else float(r["avg_hr"]),
                "temp": None if r["temp_c"] is None else float(r["temp_c"]),
                "dew": None if r["dew_point_c"] is None else float(r["dew_point_c"]),
            }
        )
    return out


def adjusted_pace(pace: float, temp: float | None, slope: float | None) -> float:
    """The pace this run would have had on a cool day. Only warmer-than-reference runs move,
    and never by a negative amount: a slope the wrong way round is not applied."""
    if temp is None or slope is None or slope <= 0 or temp <= REFERENCE_C:
        return pace
    return pace - slope * (temp - REFERENCE_C)


def bands(runs: Sequence[dict[str, Any]], units=None) -> list[dict[str, Any]]:
    """Median pace and heart rate by temperature band. Raw, not adjusted: it is the plain
    picture the regression is a more careful version of."""
    out = []
    for lo, hi in BANDS:
        sel = [
            r for r in runs
            if r["temp"] is not None
            and (lo is None or r["temp"] >= lo)
            and (hi is None or r["temp"] < hi)
        ]
        hrs = [r["hr"] for r in sel if r["hr"] is not None]
        out.append(
            {
                "label": band_label(lo, hi, units),
                # The edges in Celsius, so the page can word the band in the unit on screen.
                "lo_c": lo,
                "hi_c": hi,
                "n": len(sel),
                "median_pace_s_per_km": round(statistics.median(r["pace"] for r in sel), 1) if sel else None,
                "median_hr": round(statistics.median(hrs), 1) if hrs else None,
            }
        )
    return out


def compute_effect(store) -> dict[str, Any]:
    units = basics_mod.current_units(store)
    runs = [r for r in load_runs(store) if r["temp"] is not None]
    temps = [r["temp"] for r in runs]
    pace_temp = fit_slope(runs, "pace", "temp")
    pace_dew = fit_slope(runs, "pace", "dew")
    hr_temp = fit_slope(runs, "hr", "temp")
    hr_dew = fit_slope(runs, "hr", "dew")
    slope = pace_temp["slope"] if pace_temp["usable"] else None
    return {
        "runs_used": len(runs),
        "temp_range_c": [min(temps), max(temps)] if temps else None,
        "reference_c": REFERENCE_C,
        "pace": {"temp": pace_temp, "dew_point": pace_dew},
        "hr": {"temp": hr_temp, "dew_point": hr_dew},
        "bands": bands(runs, units),
        "adjusted": [
            {
                "activity_id": r["activity_id"],
                "day": r["day"],
                "temp_c": r["temp"],
                "pace_s_per_km": round(r["pace"], 1),
                "adjusted_pace_s_per_km": round(adjusted_pace(r["pace"], r["temp"], slope), 1),
            }
            for r in runs
        ] if slope is not None else [],
        "caveats": [
            "A regression across your runs, not an experiment: how hard you meant to go "
            "differs from run to run. Run length and the time of year are controlled for.",
            "Adjusted paces are what the run would have been at "
            f"{units_mod.round_half_up(units_mod.celsius_to_unit(REFERENCE_C, units))} "
            f"{units_mod.temperature_unit(units)}; "
            "cooler runs are left as they were.",
        ],
    }
