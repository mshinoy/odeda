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


def format_pace(seconds_per_km: float | None, units: str | None) -> str | None:
    """"5:00 /km" or "8:03 /mi". Rounds to whole seconds first, so 479.6 s is "8:00", not "7:60"."""
    if seconds_per_km is None or seconds_per_km <= 0:
        return None
    total = round(pace_to_unit(seconds_per_km, units))
    return f"{total // 60}:{total % 60:02d} {pace_unit(units)}"
