"""The weather on race morning, and what it costs on the finish range.

Two modes, because Open-Meteo's forecast reaches only about two weeks ahead:

* **typical**: the archive for the race's place, the same date (plus or minus three days) and
  the same morning hours over past years. A climate, labelled "typical for this date, not a
  forecast". Fetched once and kept.
* **forecast**: inside the forecast's reach, the real forecast for the race hours, with the
  time it was fetched. Refreshed by the automatic sync, never by a daemon of its own.

Both are kept in `app_settings` (key `race_weather`), so the app never depends on the
service being up. Reading never touches the network; only `refresh` does, and a demo never
calls it.

**The cost** is the owner's own heat curve (`weather_effect`, T94) applied to the race
temperature: seconds per kilometre per degree above 15 °C, times the distance. It is shown
beside the finish range and never folded into it (D21). When the curve is held back for lack
of data there is no cost, and the reason is given. The curve is on temperature alone, so the
dew point is shown but not priced.
"""

from __future__ import annotations

import json
import statistics
import urllib.parse
from datetime import date, datetime, timedelta, timezone
from typing import Any, Mapping, Sequence

from .. import race_place
from ..ingest import weather as weather_mod
from ..ingest.weather import Transport, UrllibTransport, WeatherError
from . import plan as plan_mod
from . import weather_effect as effect_mod

SETTING_KEY = "race_weather"
#: Open-Meteo's forecast covers today and the 15 days after; the race must fall inside.
FORECAST_REACH_DAYS = 15
#: Past years asked for, and days either side of the race date.
TYPICAL_YEARS = 15
TYPICAL_DAYS_EITHER_SIDE = 3
#: The race's own hours: the start hour and the two after (07:35 start, about 09:15 finish).
WINDOW_HOURS = 3
DEFAULT_START_HOUR = 7
#: A forecast older than this is not trusted over the climate; the sync runs every few hours.
FORECAST_STALE_HOURS = 48
#: Fewer runs than this near the race temperature makes the cost an extrapolation.
NEAR_RUNS = 5
NEAR_DEGREES = 3.0

HOURLY = "temperature_2m,relative_humidity_2m,dew_point_2m,wind_speed_10m"
FIELDS = {
    "temperature_2m": "temp_c",
    "relative_humidity_2m": "humidity_pct",
    "dew_point_2m": "dew_point_c",
    "wind_speed_10m": "wind_kmh",
}


# -- fetching (the only part that uses the network) ------------------------------------------


def _start_hour(race: Mapping[str, Any]) -> int:
    start = race.get("start_local")
    try:
        return int(str(start)[:2])
    except (TypeError, ValueError):
        return DEFAULT_START_HOUR


def _url(base: str, first: date, last: date, place: Mapping[str, Any]) -> str:
    query = urllib.parse.urlencode(
        {
            # The race's place, not the owner's: nothing personal leaves the machine.
            "latitude": f"{place['lat']:.2f}",
            "longitude": f"{place['lon']:.2f}",
            "start_date": first.isoformat(),
            "end_date": last.isoformat(),
            "hourly": HOURLY,
            "timezone": place["timezone"],
            **weather_mod.REQUEST_UNITS,
        }
    )
    return f"{base}?{query}"


def _day_means(body: Any, hours: Sequence[int]) -> dict[str, dict[str, float]]:
    """Per local day, the mean of each field over the race hours (local, as asked)."""
    weather_mod.check_units(body)
    hourly = body.get("hourly") if isinstance(body, dict) else None
    if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list):
        raise WeatherError("the weather service sent no hourly data")
    sums: dict[str, dict[str, list[float]]] = {}
    for i, stamp in enumerate(hourly["time"]):
        day, _, clock = str(stamp).partition("T")
        if int(clock[:2] or -1) not in hours:
            continue
        for key, name in FIELDS.items():
            values = hourly.get(key)
            if isinstance(values, list) and i < len(values) and values[i] is not None:
                sums.setdefault(day, {}).setdefault(name, []).append(float(values[i]))
    return {
        day: {name: sum(v) / len(v) for name, v in fields.items()}
        for day, fields in sums.items()
    }


def _same_day(race_day: date, year: int) -> date | None:
    try:
        return race_day.replace(year=year)
    except ValueError:  # 29 February
        return None


def fetch_typical(
    transport: Transport, race_day: date, hours: Sequence[int], today: date,
    place: Mapping[str, Any], pause_s: float = 0.0,
) -> list[dict[str, float]]:
    """One reading per past day near the race date, from the archive, a year per call."""
    import time as _time

    samples: list[dict[str, float]] = []
    for year in range(today.year - TYPICAL_YEARS + 1, today.year + 1):
        centre = _same_day(race_day, year)
        # This year's date, if it has not happened by a week ago, is not in the archive yet.
        if centre is None or centre + timedelta(days=TYPICAL_DAYS_EITHER_SIDE) > today - timedelta(
            days=weather_mod.ARCHIVE_LAG_DAYS
        ):
            continue
        body = transport.get_json(
            _url(
                weather_mod.ARCHIVE_URL,
                centre - timedelta(days=TYPICAL_DAYS_EITHER_SIDE),
                centre + timedelta(days=TYPICAL_DAYS_EITHER_SIDE),
                place,
            )
        )
        for day, reading in sorted(_day_means(body, hours).items()):
            if "temp_c" in reading:
                samples.append({"year": year, **reading})
        if pause_s:
            _time.sleep(pause_s)
    return samples


def fetch_forecast(
    transport: Transport, race_day: date, hours: Sequence[int], place: Mapping[str, Any]
) -> dict[str, float] | None:
    """The forecast for the race hours on race day, or None when the service has none yet."""
    body = transport.get_json(_url(weather_mod.FORECAST_URL, race_day, race_day, place))
    return _day_means(body, hours).get(race_day.isoformat())


# -- the kept copy --------------------------------------------------------------------------


def _load(store) -> dict[str, Any] | None:
    raw = store.get_setting(SETTING_KEY)
    try:
        kept = json.loads(raw) if raw else None
    except ValueError:
        return None
    return kept if isinstance(kept, dict) else None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def in_forecast_reach(race_day: date, today: date) -> bool:
    return 0 <= (race_day - today).days <= FORECAST_REACH_DAYS


def refresh(
    store,
    transport: Transport | None = None,
    today: date | None = None,
    now: datetime | None = None,
    pause_s: float = weather_mod.PAUSE_S,
) -> dict[str, Any]:
    """Fetch what is missing or out of date for the goal race, and keep it.

    The climate once per race; the forecast on every call while the race is in reach.
    A failure leaves what was kept as it was and is reported, never raised.
    """
    today = today or date.today()
    now = now or _now()
    race = plan_mod.goal_race(store, today)
    if race is None:
        return {"state": "skipped", "message": "No race ahead."}
    place = race_place.resolve(store, race)
    if not place["complete"]:
        return {"state": "skipped", "message": race_place.NOT_SET}
    race_day = date.fromisoformat(race["date"])
    hours = [h for h in range(_start_hour(race), _start_hour(race) + WINDOW_HOURS)]
    transport = transport or UrllibTransport()
    where = _where(place)

    kept = _load(store) or {}
    if (
        kept.get("race_date") != race["date"]
        or kept.get("hours") != hours
        or kept.get("place") != where
    ):
        kept = {"race_date": race["date"], "hours": hours, "place": where}
    done: list[str] = []
    try:
        if "typical" not in kept:
            samples = fetch_typical(transport, race_day, hours, today, place, pause_s)
            kept["typical"] = {"fetched_at": _stamp(now), "samples": samples}
            done.append("typical conditions")
        if in_forecast_reach(race_day, today):
            reading = fetch_forecast(transport, race_day, hours, place)
            if reading is not None:
                kept["forecast"] = {"fetched_at": _stamp(now), **reading}
                done.append("forecast")
    except WeatherError as exc:
        # Keep whatever did arrive before the failure.
        if done:
            store.set_setting(SETTING_KEY, json.dumps(kept))
        return {"state": "error", "message": f"Race-day weather: {exc}"}
    if not done:
        return {"state": "skipped", "message": "Race-day weather up to date."}
    store.set_setting(SETTING_KEY, json.dumps(kept))
    return {"state": "done", "message": f"Race-day weather: {', '.join(done)}."}


_LEGACY_WHERE = {"lat": race_place.LEGACY["lat"], "lon": race_place.LEGACY["lon"],
                 "tz": race_place.LEGACY["timezone"]}


def _where_or_none(place: Mapping[str, Any]) -> dict[str, Any] | None:
    return _where(place) if place["complete"] else None


def _where(place: Mapping[str, Any]) -> dict[str, Any]:
    """What the kept readings were fetched for, so another place refetches them."""
    return {"lat": round(place["lat"], 2), "lon": round(place["lon"], 2), "tz": place["timezone"]}


# -- reading --------------------------------------------------------------------------------


def _percentile(values: Sequence[float], q: float) -> float:
    ordered = sorted(values)
    pos = (len(ordered) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)


def summarise_typical(samples: Sequence[Mapping[str, float]]) -> dict[str, Any] | None:
    """The typical race morning: median of each field, and the 10th to 90th percentile of
    temperature as the spread (a cold morning and a warm one)."""
    temps = [s["temp_c"] for s in samples if "temp_c" in s]
    if not temps:
        return None

    def median(name: str) -> float | None:
        vals = [s[name] for s in samples if name in s]
        return None if not vals else statistics.median(vals)

    return {
        "temp_c": statistics.median(temps),
        "temp_low_c": _percentile(temps, 0.10),
        "temp_high_c": _percentile(temps, 0.90),
        "dew_point_c": median("dew_point_c"),
        "humidity_pct": median("humidity_pct"),
        "wind_kmh": median("wind_kmh"),
        "years": len({int(s["year"]) for s in samples if "year" in s}),
        "samples": len(temps),
    }


def heat_cost(
    store, distance_m: float | None, temp_c: float | None, warm_c: float | None = None,
    effect: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """What the owner's heat curve says the race temperature adds to the finish time.

    `state`: `cost` (seconds given), `none` (at or under the reference, nothing to add) or
    `held_back` (the curve is not trustworthy yet; `reason` says why).
    """
    effect = effect if effect is not None else effect_mod.compute_effect(store)
    fit = effect["pace"]["temp"]
    out: dict[str, Any] = {
        "state": "held_back", "seconds": None, "seconds_warm": None, "per_km_s": None,
        "slope_s_per_km_per_c": None, "reason": None, "near_runs": None,
    }
    if temp_c is None:
        out["reason"] = "No temperature to price."
        return out
    if not fit["usable"] or fit["slope"] is None or fit["slope"] <= 0:
        out["reason"] = fit["reason"] or "Your runs do not show heat slowing you down."
        return out
    slope = float(fit["slope"])
    out["slope_s_per_km_per_c"] = round(slope, 2)
    ref = effect_mod.REFERENCE_C
    km = (distance_m or 0.0) / 1000.0

    def over(t: float) -> float:
        return slope * max(0.0, t - ref) * km

    out["per_km_s"] = round(slope * max(0.0, temp_c - ref), 1)
    out["seconds"] = round(over(temp_c), 1)
    if warm_c is not None:
        out["seconds_warm"] = round(over(warm_c), 1)
    out["state"] = "cost" if temp_c > ref else "none"
    # How many of the owner's runs were near this temperature: the curve is a line through
    # runs that were mostly hotter, so near the reference it is more of a guess.
    runs = [r for r in effect_mod.load_runs(store) if r["temp"] is not None]
    out["near_runs"] = sum(1 for r in runs if abs(r["temp"] - temp_c) <= NEAR_DEGREES)
    return out


def _label(mode: str, fetched_at: str | None) -> str:
    if mode == "forecast":
        return f"Forecast, fetched {fetched_at}" if fetched_at else "Forecast"
    return "Typical for this date, not a forecast"


def _pick(kept: Mapping[str, Any] | None, race_day: date, today: date, now: datetime):
    """(mode, weather, years, samples, fetched_at, note) from what is kept."""
    if kept is None:
        return None
    forecast = kept.get("forecast")
    note = None
    if forecast and in_forecast_reach(race_day, today):
        try:
            age = now - datetime.fromisoformat(forecast["fetched_at"].replace("Z", "+00:00"))
        except (KeyError, ValueError):
            age = None
        if age is not None and age <= timedelta(hours=FORECAST_STALE_HOURS):
            weather = {k: forecast.get(k) for k in FIELDS.values()}
            return "forecast", weather, None, None, forecast["fetched_at"], None
        note = "The last forecast is out of date, so the typical conditions are shown."
    typical = kept.get("typical")
    if typical:
        summary = summarise_typical(typical.get("samples") or [])
        if summary is not None:
            return "typical", summary, summary["years"], summary["samples"], typical["fetched_at"], note
    return None


#: A fixed stand-in for a demo, which never calls the network: a mild morning with a spread.
SYNTHETIC_SAMPLES = [
    {"year": 2000 + i % 12, "temp_c": 15.0 + (i % 9) * 0.8, "dew_point_c": 9.0 + (i % 5) * 0.5,
     "humidity_pct": 66.0 + (i % 7), "wind_kmh": 12.0 + (i % 4)}
    for i in range(60)
]


def compute_race_weather(
    store, today: date | None = None, now: datetime | None = None, demo: bool = False,
    effect: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Everything `/api/race/weather` returns. Reads the kept copy only."""
    today = today or date.today()
    now = now or _now()
    race = plan_mod.goal_race(store, today)
    empty = {
        "race": None, "days_to_go": None, "mode": None, "label": None, "fetched_at": None,
        "window": None, "place": None, "weather": None, "years": None, "samples": None, "cost": None,
        "notes": [],
    }
    if race is None:
        return empty
    race_day = date.fromisoformat(race["date"])
    start = _start_hour(race)
    hours = f"{start:02d}:00 to {start + WINDOW_HOURS - 1:02d}:59"
    kept = (
        {"typical": {"fetched_at": None, "samples": SYNTHETIC_SAMPLES}}
        if demo
        else _load(store)
    )
    place = race_place.resolve(store, race)
    if kept is not None and not demo and kept.get("race_date") != race["date"]:
        kept = None  # kept for another race
    # Readings kept before the place was recorded with them were fetched for Doha, the only
    # place there was: they stay valid for Doha and for no other place.
    if kept is not None and not demo and kept.get("place", _LEGACY_WHERE) != _where_or_none(place):
        kept = None
    picked = _pick(kept, race_day, today, now)
    base = {
        **empty,
        "race": dict(race),
        "days_to_go": (race_day - today).days,
        "window": f"{hours} local",
        "place": place["name"],
    }
    if not place["complete"] and not demo:
        base["notes"] = [race_place.NOT_SET]
        return base
    if picked is None:
        base["notes"] = ["No race-day weather is kept yet; the next sync fetches it."]
        return base
    mode, weather, years, samples, fetched_at, note = picked
    warm = weather.get("temp_high_c") if mode == "typical" else None
    cost = heat_cost(store, race.get("distance_m"), weather.get("temp_c"), warm, effect)
    notes = [note] if note else []
    if mode == "typical":
        notes.append(
            f"From {samples} mornings over {years} years; the forecast takes over about "
            f"{FORECAST_REACH_DAYS} days before the race."
        )
    if cost["state"] != "held_back" and (cost["near_runs"] or 0) < NEAR_RUNS:
        notes.append(
            "Few of your runs were this cool, so the cost is the curve carried past your data."
        )
    if cost["state"] != "held_back":
        notes.append(
            "The curve is on temperature, not dew point. It is not folded into the finish "
            "range; the best efforts behind that range were run in their own weather."
        )
    return {
        **base, "mode": mode, "label": _label(mode, fetched_at), "fetched_at": fetched_at,
        "weather": weather, "years": years, "samples": samples, "cost": cost, "notes": notes,
    }
