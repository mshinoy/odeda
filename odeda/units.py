"""Units, for the few places the server words a number itself.

Storage is always metres, seconds (pace: seconds per km), m/s, degrees Celsius, millimetres
and kilograms. The page converts what it draws (`frontend/src/lib/format.ts`); this is for text
the backend writes (the assistant's answers, the weekly digest, the plan's own lines), so it
can say miles to someone who chose them.

One table, `TABLE`, holds every measure, its allowed units and the exact factor of each (1 mile
= 1609.344 m, 1 ft = 0.3048 m, 1 lb = 0.45359237 kg, 1 mph = 0.44704 m/s, 1 knot = 1852/3600 m/s,
degrees F = C x 9/5 + 32). `frontend/src/lib/unitsTable.json` is the shared copy: a test on each
side fails if either table drifts from it. Which unit applies is a `UnitChoices`: one unit per
measure, starting from a Metric or Imperial preset and overridable one measure at a time.
Every function here takes `units` as a preset name, a `UnitChoices`, or None (metric).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from typing import Literal

UnitSystem = Literal["metric", "imperial"]

METRES_PER_MILE = 1609.344
METRES_PER_FOOT = 0.3048
KG_PER_POUND = 0.45359237
KG_PER_STONE = 14 * KG_PER_POUND  # 6.35029318 exactly
MPS_PER_MPH = 0.44704
MPS_PER_KNOT = 1852.0 / 3600.0
MPS_PER_KMH = 1.0 / 3.6
MM_PER_INCH = 25.4


@dataclass(frozen=True)
class UnitSpec:
    key: str
    label: str  # what is printed after a number: "km", "/mi", "°F"
    word: str  # for a sentence: "kilometres", "miles"
    kind: str  # "linear", "pace" or "affine"
    base_per_unit: float = 1.0  # linear: base units in one of this unit
    metres: float = 1000.0  # pace: the distance the pace is per
    scale: float = 1.0  # affine: value = base * scale + offset
    offset: float = 0.0

    def from_base(self, base: float) -> float:
        if self.kind == "pace":
            return base * self.metres / 1000.0
        if self.kind == "affine":
            return base * self.scale + self.offset
        return base / self.base_per_unit

    def to_base(self, value: float) -> float:
        if self.kind == "pace":
            return value * 1000.0 / self.metres
        if self.kind == "affine":
            return (value - self.offset) / self.scale
        return value * self.base_per_unit

    def delta_from_base(self, base: float) -> float:
        """A difference, not a position: 10 C apart is 18 F apart (no offset)."""
        if self.kind == "affine":
            return base * self.scale
        return self.from_base(base)


def _lin(key: str, per: float, label: str, word: str) -> UnitSpec:
    return UnitSpec(key, label, word, "linear", base_per_unit=per)


_SPEED = {
    "km/h": _lin("km/h", MPS_PER_KMH, "km/h", "km/h"),
    "mph": _lin("mph", MPS_PER_MPH, "mph", "mph"),
    "m/s": _lin("m/s", 1.0, "m/s", "m/s"),
    "kn": _lin("kn", MPS_PER_KNOT, "kn", "knots"),
}

#: measure -> unit key -> spec. The base unit of each measure is in `BASE`.
TABLE: dict[str, dict[str, UnitSpec]] = {
    "distance": {"km": _lin("km", 1000.0, "km", "kilometres"), "mi": _lin("mi", METRES_PER_MILE, "mi", "miles")},
    "pace": {
        "min/km": UnitSpec("min/km", "/km", "per kilometre", "pace", metres=1000.0),
        "min/mi": UnitSpec("min/mi", "/mi", "per mile", "pace", metres=METRES_PER_MILE),
    },
    "speed": dict(_SPEED),
    "wind": dict(_SPEED),
    "temperature": {
        "C": UnitSpec("C", "°C", "°C", "affine"),
        "F": UnitSpec("F", "°F", "°F", "affine", scale=1.8, offset=32.0),
    },
    "elevation": {"m": _lin("m", 1.0, "m", "metres"), "ft": _lin("ft", METRES_PER_FOOT, "ft", "feet")},
    "rain": {"mm": _lin("mm", 1.0, "mm", "mm"), "in": _lin("in", MM_PER_INCH, "in", "inches")},
    "weight": {
        "kg": _lin("kg", 1.0, "kg", "kilograms"),
        "lb": _lin("lb", KG_PER_POUND, "lb", "pounds"),
        "st": _lin("st", KG_PER_STONE, "st", "stone"),
    },
}
BASE = {"distance": "m", "pace": "s/km", "speed": "m/s", "wind": "m/s", "temperature": "°C",
        "elevation": "m", "rain": "mm", "weight": "kg"}
MEASURES = tuple(TABLE)

PRESETS: dict[str, dict[str, str]] = {
    "metric": {"distance": "km", "pace": "min/km", "speed": "km/h", "wind": "km/h", "temperature": "C",
               "elevation": "m", "rain": "mm", "weight": "kg"},
    "imperial": {"distance": "mi", "pace": "min/mi", "speed": "mph", "wind": "mph", "temperature": "F",
                 "elevation": "ft", "rain": "in", "weight": "lb"},
}


def round_half_up(x: float) -> int:
    """Whole number, halves up: the same rule as JavaScript's Math.round, so the page and the
    server say the same thing (Python's own round() goes to the even number)."""
    return math.floor(x + 0.5)


@dataclass(frozen=True)
class UnitChoices:
    """One unit per measure."""

    distance: str = "km"
    pace: str = "min/km"
    speed: str = "km/h"
    wind: str = "km/h"
    temperature: str = "C"
    elevation: str = "m"
    rain: str = "mm"
    weight: str = "kg"

    def get(self, measure: str) -> str:
        return getattr(self, measure)

    def as_dict(self) -> dict[str, str]:
        return {m: self.get(m) for m in MEASURES}

    def spec(self, measure: str) -> UnitSpec:
        return TABLE[measure][self.get(measure)]

    def preset(self) -> str | None:
        """"metric" or "imperial" when the choices are exactly that preset, else None."""
        for name, values in PRESETS.items():
            if self.as_dict() == values:
                return name
        return None


METRIC = UnitChoices()
IMPERIAL = UnitChoices(**PRESETS["imperial"])


def choices_for(preset: str | None, overrides: dict[str, str] | None = None) -> UnitChoices:
    """A preset ("metric" unless named imperial) with per-measure overrides on top. An override
    naming an unknown measure or unit is ignored, never guessed at."""
    base = IMPERIAL if preset == "imperial" else METRIC
    valid = {m: u for m, u in (overrides or {}).items() if m in TABLE and u in TABLE[m]}
    return replace(base, **valid)


def resolve(units: "str | UnitChoices | None") -> UnitChoices:
    return units if isinstance(units, UnitChoices) else choices_for(units)


def convert(measure: str, base_value: float, units: "str | UnitChoices | None" = None) -> float:
    """A stored value in the unit chosen for its measure."""
    return resolve(units).spec(measure).from_base(base_value)


def unit_label(measure: str, units: "str | UnitChoices | None" = None) -> str:
    return resolve(units).spec(measure).label


def is_imperial(units: "str | UnitChoices | None") -> bool:
    """True only when every measure is the imperial one. Prefer the measure's own unit."""
    return resolve(units).preset() == "imperial"


def distance_unit(units) -> str:
    """"km" or "mi"."""
    return resolve(units).spec("distance").label


def distance_word(units) -> str:
    """"kilometres" or "miles", for a sentence."""
    return resolve(units).spec("distance").word


def km_to_unit(km: float, units) -> float:
    """Kilometres as kilometres or miles."""
    return resolve(units).spec("distance").from_base(km * 1000.0)


def metres_to_unit(metres: float, units) -> float:
    return resolve(units).spec("distance").from_base(metres)


def unit_to_metres(value: float, units) -> float:
    return resolve(units).spec("distance").to_base(value)


def pace_unit(units) -> str:
    return resolve(units).spec("pace").label


def pace_to_unit(seconds_per_km: float, units) -> float:
    """Seconds per km as seconds per km or per mile."""
    return resolve(units).spec("pace").from_base(seconds_per_km)


def speed_unit(units) -> str:
    return resolve(units).spec("speed").label


def kmh_to_unit(kmh: float, units) -> float:
    return resolve(units).spec("speed").from_base(kmh * MPS_PER_KMH)


def wind_unit(units) -> str:
    return resolve(units).spec("wind").label


def kmh_to_wind(kmh: float, units) -> float:
    """A wind speed stored in km/h, in the wind unit chosen."""
    return resolve(units).spec("wind").from_base(kmh * MPS_PER_KMH)


def elevation_unit(units) -> str:
    return resolve(units).spec("elevation").label


def metres_height_to_unit(metres: float, units) -> float:
    return resolve(units).spec("elevation").from_base(metres)


def temperature_unit(units) -> str:
    return resolve(units).spec("temperature").label


def celsius_to_unit(celsius: float, units) -> float:
    return resolve(units).spec("temperature").from_base(celsius)


def celsius_delta_to_unit(delta_c: float, units) -> float:
    return resolve(units).spec("temperature").delta_from_base(delta_c)


def rain_unit(units) -> str:
    return resolve(units).spec("rain").label


def mm_to_unit(mm: float, units) -> float:
    return resolve(units).spec("rain").from_base(mm)


def weight_unit(units) -> str:
    return resolve(units).spec("weight").label


def kg_to_unit(kg: float, units) -> float:
    return resolve(units).spec("weight").from_base(kg)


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
    total = round_half_up(pace_to_unit(seconds_per_km, units))
    return f"{total // 60}:{total % 60:02d} {pace_unit(units)}"


# ---------------------------------------------------------------------------
# Incoming data: each source's unit, converted where it enters
# ---------------------------------------------------------------------------
#
# Everything is stored as metres, seconds, m/s, degrees Celsius, millimetres and kilograms.
# A source whose numbers arrive in another unit is converted by exactly one of these named
# helpers, so "what unit is this field?" is answered by reading the call, and
# `docs/units.md` lists every source, field, arrival unit and stored unit. A value whose
# unit is not known is never converted: the caller leaves it out and says so.


def _scaled(value: float | None, divisor: float) -> float | None:
    return None if value is None else value / divisor


def garmin_export_distance_m(centimetres: float | None) -> float | None:
    """The Garmin data export (GDPR ZIP) writes distance in centimetres."""
    return _scaled(centimetres, 100.0)


def garmin_export_elevation_m(centimetres: float | None) -> float | None:
    """The export writes elevation gain in centimetres."""
    return _scaled(centimetres, 100.0)


def garmin_export_duration_s(milliseconds: float | None) -> float | None:
    """The export writes durations in milliseconds."""
    return _scaled(milliseconds, 1000.0)


def garmin_export_speed_mps(millimetres_per_second: float | None) -> float | None:
    """The export's speeds are read as millimetres per second. UNVERIFIED against a real
    export file (the tests' sample is hand-written and no real export is on this install);
    `normalize_export_activity` therefore keeps `distance / moving time`, whose units are
    known, whenever the two differ by more than a factor of `EXPORT_SPEED_RATIO`."""
    return _scaled(millimetres_per_second, 1000.0)


#: How far an export's own speed may sit from distance / moving time (a factor either way)
#: before it is distrusted. Stopped time alone moves the two by well under this; a speed
#: in the wrong unit is out by 10x or more.
EXPORT_SPEED_RATIO = 2.0


def garmin_weight_kg(grams: float | None) -> float | None:
    """Garmin Connect's weight service reports grams."""
    return _scaled(grams, 1000.0)


def google_health_weight_kg(grams: float | None) -> float | None:
    """Google Health (Fitbit) `weightGrams` is grams, always."""
    return _scaled(grams, 1000.0)


def epoch_ms_to_s(milliseconds: float | None) -> float | None:
    """Garmin timestamps are epoch milliseconds."""
    return _scaled(milliseconds, 1000.0)


# ---------------------------------------------------------------------------
# What the assistant is told
# ---------------------------------------------------------------------------

#: The word a key takes once its number is in a unit: weight_kg -> weight_lb.
_KEY_WORD = {
    ("distance", "mi"): "miles",
    ("wind", "mph"): "mph", ("wind", "m/s"): "ms", ("wind", "kn"): "kn", ("wind", "km/h"): "kmh",
    ("speed", "mph"): "mph", ("speed", "m/s"): "ms", ("speed", "kn"): "kn", ("speed", "km/h"): "kmh",
    ("weight", "lb"): "lb", ("weight", "st"): "st", ("weight", "kg"): "kg",
    ("elevation", "ft"): "ft", ("elevation", "m"): "m",
    ("rain", "in"): "in", ("rain", "mm"): "mm",
    ("temperature", "F"): "f", ("temperature", "C"): "c",
}

_TOKEN = {"km": "distance", "kg": "weight"}
_WIND_KEYS = ("wind_kmh", "gust_kmh")
_PACE_SUFFIX = "_s_per_km"
_ELEVATION_KEYS = {"climb_m": "climb", "elevation_gain_m": "elevation_gain"}


def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _swap_token(key: str, token: str, new: str) -> str | None:
    """`weekly_km_avg` with token km -> `weekly_miles_avg`; None when the key lacks the token.

    A key is left alone when the token is a divisor (`load_per_km`, `watts_per_kg`: a rate per
    unit, which a plain scale would get wrong) or when the number is a percentage
    (`km_done_pct`), so only a plain amount is ever converted."""
    parts = key.split("_")
    if token not in parts or "pct" in parts:
        return None
    at = parts.index(token)
    if at > 0 and parts[at - 1] == "per":
        return None
    return "_".join(new if part == token else part for part in parts)


def localize(value: object, units) -> object:
    """A tool result with its distances, paces, climb, wind, temperatures, rain and weights in
    the unit chosen for each, so the assistant says miles to someone who reads miles without
    doing arithmetic of its own.

    A measure left in its stored unit is returned unchanged. A converted key is renamed so a
    number never carries the wrong unit under the old name: `km` and `weekly_km_avg` become
    `miles` and `weekly_miles_avg`, `pace_s_per_km` becomes `pace_s_per_mile`, `temp_c` becomes
    `temp_f`, `wind_kmh` becomes `wind_mph` (or `wind_ms`, `wind_kn`), `weight_kg` becomes
    `weight_lb`. `distance_m` stays in metres and gains a `distance_miles` beside it.
    """
    ch = resolve(units)
    if ch == METRIC:
        return value
    if isinstance(value, list):
        return [localize(v, ch) for v in value]
    if not isinstance(value, dict):
        return value
    out: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not _number(item):
            out[key] = localize(item, ch)
            continue
        number = float(item)  # type: ignore[arg-type]
        out[key] = item
        if key.endswith(_PACE_SUFFIX):
            if ch.pace != "min/km":
                del out[key]
                out[key[: -len(_PACE_SUFFIX)] + "_s_per_mile"] = round(pace_to_unit(number, ch), 1)
        elif key in _WIND_KEYS:
            if ch.wind != "km/h":
                del out[key]
                stem = key[: -len("_kmh")]
                out[f"{stem}_{_KEY_WORD[('wind', ch.wind)]}"] = round(kmh_to_wind(number, ch), 1)
        elif key == "precip_mm":
            if ch.rain != "mm":
                del out[key]
                out["precip_" + _KEY_WORD[("rain", ch.rain)]] = round(mm_to_unit(number, ch), 2)
        elif key in _ELEVATION_KEYS:
            if ch.elevation != "m":
                del out[key]
                out[_ELEVATION_KEYS[key] + "_" + _KEY_WORD[("elevation", ch.elevation)]] = round(
                    metres_height_to_unit(number, ch), 1
                )
        elif key.endswith("_c") and ("temp" in key or key in ("feels_like_c", "dew_point_c")):
            if ch.temperature != "C":
                del out[key]
                out[key[:-2] + "_" + _KEY_WORD[("temperature", ch.temperature)]] = round(
                    celsius_to_unit(number, ch), 1
                )
        elif key == "distance_m":
            if ch.distance != "km":
                out["distance_miles"] = round(metres_to_unit(number, ch), 2)
        elif ch.distance != "km" and _swap_token(key, "km", "miles"):
            del out[key]
            out[_swap_token(key, "km", "miles")] = round(km_to_unit(number, ch), 2)  # type: ignore[index]
        elif ch.weight != "kg" and _swap_token(key, "kg", _KEY_WORD[("weight", ch.weight)]):
            del out[key]
            out[_swap_token(key, "kg", _KEY_WORD[("weight", ch.weight)])] = round(  # type: ignore[index]
                kg_to_unit(number, ch), 1
            )
    return out


_DEFAULT_UNIT = {m: PRESETS["metric"][m] for m in MEASURES}


def prompt_note(units) -> str:
    """A paragraph for the assistant's instructions; empty when every measure is in the
    stored unit, which is what the tools already speak."""
    ch = resolve(units)
    if ch == METRIC:
        return ""
    lines = []
    if ch.distance != "km":
        lines.append("distances are in miles (keys like `miles`, `*_miles`)")
    if ch.pace != "min/km":
        lines.append("pace is seconds per mile (`*_s_per_mile`)")
    if ch.elevation != "m":
        lines.append("climb is in feet (`*_ft`)")
    if ch.temperature != "C":
        lines.append("temperature is in °F (`*_f`)")
    if ch.wind != "km/h":
        lines.append(f"wind is in {ch.spec('wind').word} (`*_{_KEY_WORD[('wind', ch.wind)]}`)")
    if ch.rain != "mm":
        lines.append("rain is in inches (`*_in`)")
    if ch.weight != "kg":
        lines.append(f"body and lifted weight is in {ch.spec('weight').word} (`*_{ch.weight}`)")
    raw = []
    if ch.distance != "km" or ch.pace != "min/km":
        raw.append("1 mile = 1609.344 m; pace per mile = 1609.344 / speed in m/s seconds")
    if ch.weight != "kg":
        raw.append("1 lb = 0.45359237 kg, 1 stone = 14 lb")
    named = ", ".join(
        ch.spec(m).word
        for m in ("distance", "pace", "elevation", "temperature", "wind", "rain", "weight")
        if ch.get(m) != _DEFAULT_UNIT[m]
    )
    return (
        f"\n\nThe athlete reads {named}, not the metric defaults. Tool results are already "
        "converted, per measure: " + "; ".join(lines) + ". Say each in the unit named. "
        "Measures not listed are in the stored unit (km, min/km, m, °C, km/h, mm, kg). Raw "
        "`distance_m` and what run_query returns are still metres, seconds, m/s and kg"
        + (": convert them (" + "; ".join(raw) + ")" if raw else "")
        + ". Race and best-effort names stay as they are called (5 k, 10 k, half marathon)."
    )
