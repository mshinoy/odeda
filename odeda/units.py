"""Metric and imperial, for the few places the server words a number itself.

Storage is always metres, seconds and degrees Celsius. The page converts what it draws
(`frontend/src/lib/format.ts`); this is for text the backend writes (the assistant's
answers, the weekly digest, the plan's own lines), so it can say miles to someone who
chose them. The factors are exact definitions, not approximations.
"""

from __future__ import annotations

from typing import Literal

UnitSystem = Literal["metric", "imperial"]

METRES_PER_MILE = 1609.344
METRES_PER_FOOT = 0.3048


def is_imperial(units: str | None) -> bool:
    return units == "imperial"


def distance_unit(units: str | None) -> str:
    """"km" or "mi"."""
    return "mi" if is_imperial(units) else "km"


def distance_word(units: str | None) -> str:
    """"kilometres" or "miles", for a sentence."""
    return "miles" if is_imperial(units) else "kilometres"


def km_to_unit(km: float, units: str | None) -> float:
    """Kilometres as kilometres or miles."""
    return km * 1000.0 / METRES_PER_MILE if is_imperial(units) else km


def metres_to_unit(metres: float, units: str | None) -> float:
    return metres / METRES_PER_MILE if is_imperial(units) else metres / 1000.0


def unit_to_metres(value: float, units: str | None) -> float:
    return value * METRES_PER_MILE if is_imperial(units) else value * 1000.0


def pace_unit(units: str | None) -> str:
    return "/mi" if is_imperial(units) else "/km"


def pace_to_unit(seconds_per_km: float, units: str | None) -> float:
    """Seconds per km as seconds per km or per mile."""
    return seconds_per_km * METRES_PER_MILE / 1000.0 if is_imperial(units) else seconds_per_km


def speed_unit(units: str | None) -> str:
    return "mph" if is_imperial(units) else "km/h"


def kmh_to_unit(kmh: float, units: str | None) -> float:
    return kmh * 1000.0 / METRES_PER_MILE if is_imperial(units) else kmh


def elevation_unit(units: str | None) -> str:
    return "ft" if is_imperial(units) else "m"


def metres_height_to_unit(metres: float, units: str | None) -> float:
    return metres / METRES_PER_FOOT if is_imperial(units) else metres


def temperature_unit(units: str | None) -> str:
    return "°F" if is_imperial(units) else "°C"


def celsius_to_unit(celsius: float, units: str | None) -> float:
    return celsius * 9.0 / 5.0 + 32.0 if is_imperial(units) else celsius


def format_distance_km(km: float, units: str | None, digits: int = 1) -> str:
    """A distance given in kilometres, said in the unit in force: "12.3 km" or "7.6 mi"."""
    return f"{km_to_unit(km, units):.{digits}f} {distance_unit(units)}"


def format_km_plain(km: float, units: str | None) -> str:
    """A distance given in kilometres, in the unit in force, without a trailing ".0":
    5 km stays "5 km" and is "3.1 mi" on imperial."""
    return f"{km_to_unit(km, units):.1f}".removesuffix(".0") + f" {distance_unit(units)}"


def format_pace(seconds_per_km: float | None, units: str | None) -> str | None:
    """"5:00 /km" or "8:03 /mi". Rounds to whole seconds first, so 479.6 s is "8:00", not "7:60"."""
    if seconds_per_km is None or seconds_per_km <= 0:
        return None
    total = round(pace_to_unit(seconds_per_km, units))
    return f"{total // 60}:{total % 60:02d} {pace_unit(units)}"


# ---------------------------------------------------------------------------
# What the assistant is told
# ---------------------------------------------------------------------------

#: Keys whose number is a distance in kilometres, and the name they take in miles.
_KM_KEYS = {"km": "miles", "km_per_week": "miles_per_week"}
_PACE_SUFFIX = "_s_per_km"
_RENAMES = {  # key -> (new key, converter)
    "climb_m": ("climb_ft", lambda v: v / METRES_PER_FOOT),
    "elevation_gain_m": ("elevation_gain_ft", lambda v: v / METRES_PER_FOOT),
    "wind_kmh": ("wind_mph", lambda v: v * 1000.0 / METRES_PER_MILE),
    "gust_kmh": ("gust_mph", lambda v: v * 1000.0 / METRES_PER_MILE),
    "precip_mm": ("precip_in", lambda v: v / 25.4),
}


def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def localize(value: object, units: str | None) -> object:
    """A tool result with its distances, paces, climb, wind and temperatures in the unit
    in force, so the assistant says miles to someone who reads miles without doing
    arithmetic of its own.

    Metric returns the value unchanged. Imperial renames a converted key (`km` becomes
    `miles`, `pace_s_per_km` becomes `pace_s_per_mile`, `temp_c` becomes `temp_f`) so a
    number is never left carrying the wrong unit under the old name. `distance_m` stays in
    metres and gains a `distance_miles` beside it.
    """
    if not is_imperial(units):
        return value
    if isinstance(value, list):
        return [localize(v, units) for v in value]
    if not isinstance(value, dict):
        return value
    out: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not _number(item):
            out[key] = localize(item, units)
            continue
        number = float(item)  # type: ignore[arg-type]
        if key.endswith(_PACE_SUFFIX):
            out[key[: -len(_PACE_SUFFIX)] + "_s_per_mile"] = round(pace_to_unit(number, units), 1)
        elif key in _KM_KEYS:
            out[_KM_KEYS[key]] = round(km_to_unit(number, units), 2)
        elif key.endswith("_km"):
            out[key[: -len("_km")] + "_miles"] = round(km_to_unit(number, units), 2)
        elif key in _RENAMES:
            new, convert = _RENAMES[key]
            out[new] = round(convert(number), 1)
        elif key.endswith("_c") and ("temp" in key or key in ("feels_like_c", "dew_point_c")):
            out[key[:-2] + "_f"] = round(celsius_to_unit(number, units), 1)
        elif key == "distance_m":
            out[key] = item
            out["distance_miles"] = round(metres_to_unit(number, units), 2)
        else:
            out[key] = item
    return out


def prompt_note(units: str | None) -> str:
    """A paragraph for the assistant's instructions; empty for metric, which is what the
    tools already speak."""
    if not is_imperial(units):
        return ""
    return (
        "\n\nThe athlete reads miles, not kilometres. Tool results are already converted: "
        "distances are in miles (keys like `miles`, `*_miles`), pace is seconds per mile "
        "(`*_s_per_mile`), climb is in feet (`*_ft`), temperature in °F (`*_f`), wind in mph, "
        "rain in inches. Say 'miles', 'min/mile', 'feet' and '°F'. Raw `distance_m` and what "
        "run_query returns are still metres, seconds and m/s: convert them (1 mile = 1609.344 m; "
        "pace per mile = 1609.344 / speed in m/s seconds) and say miles. Race and best-effort "
        "names stay as they are called (5 k, 10 k, half marathon)."
    )
