"""Where the goal race is run, and in which time zone (T177, D43).

It used to be Doha's for every install: a constant for the zone, a latitude and longitude
for the race-morning weather, and `+3 h` for `import-fit`. Now it comes from the race.

**Where each part is read from, first that has it:**

1. The goal race's own calendar event: the zone its DTSTART names (`TZID`), a `GEO` point,
   and its `LOCATION` text for the name.
2. What the owner saved in Settings (`race.*` in `app_settings`): name, zone, latitude and
   longitude.
3. For the *zone* only, the owner's own zone (`TZ`, set in Settings > Basics). Calendars and
   FIT files need a clock before anyone has said where the race is; the owner's zone is the
   honest guess for that, and a runner who trains where they race needs to do nothing.

Latitude and longitude have no such guess. With neither a calendar point nor a saved one
the weather has nowhere to be asked for, and says so rather than guessing a city.

Stored values are a zone name and decimal degrees. Nothing here is a display unit.
"""

from __future__ import annotations

import urllib.parse
from datetime import date
from typing import Any, Mapping
from zoneinfo import ZoneInfo

from . import basics
from .ingest.weather import Transport, UrllibTransport

KEY_NAME = "race.place_name"
KEY_TZ = "race.timezone"
KEY_LAT = "race.lat"
KEY_LON = "race.lon"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
#: What the install held before the place came from the race: Doha, the Corniche. Used once,
#: by `adopt_legacy`, for an install whose kept race weather was fetched with these.
LEGACY = {"name": "Doha", "timezone": "Asia/Qatar", "lat": 25.32, "lon": 51.53}

NOT_SET = (
    "The race's place is not set. Add a LOCATION and GEO to the race's calendar event, or "
    "set the race location in Settings."
)


def saved(store) -> dict[str, Any]:
    """What Settings holds, each part `None` when unset or unreadable."""

    def number(key: str, lo: float, hi: float) -> float | None:
        raw = store.get_setting(key)
        try:
            value = float(raw) if raw not in (None, "") else None
        except ValueError:
            return None
        return value if value is not None and lo <= value <= hi else None

    tz = (store.get_setting(KEY_TZ) or "").strip()
    try:
        tz = basics.validate_timezone(tz) if tz else None
    except ValueError:
        tz = None
    return {
        "name": (store.get_setting(KEY_NAME) or "").strip() or None,
        "timezone": tz,
        "lat": number(KEY_LAT, -90, 90),
        "lon": number(KEY_LON, -180, 180),
    }


def _clean_number(value: Any, name: str, lo: float, hi: float) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number") from None
    if not lo <= number <= hi:
        raise ValueError(f"{name} must be between {lo:g} and {hi:g}")
    return number


def save(store, name: str | None, timezone: str | None, lat: Any, lon: Any) -> dict[str, Any]:
    """Validate and store the race location. Empty parts are cleared; a point needs both
    its latitude and its longitude."""
    clean_name = (name or "").strip() or None
    tz = basics.validate_timezone(timezone) if (timezone or "").strip() else None
    la = _clean_number(lat, "latitude", -90, 90)
    lo = _clean_number(lon, "longitude", -180, 180)
    if (la is None) != (lo is None):
        raise ValueError("give both a latitude and a longitude, or neither")
    for key, value in (
        (KEY_NAME, clean_name), (KEY_TZ, tz),
        (KEY_LAT, None if la is None else repr(la)), (KEY_LON, None if lo is None else repr(lo)),
    ):
        store.set_setting(key, value if value is not None else "")
    return saved(store)


def adopt_legacy(store) -> bool:
    """One time, at start-up: an install that already holds race weather fetched for Doha
    keeps Doha as its saved race location, so nothing changes for it when the place stops
    being a constant. A new install has no kept weather and is not touched."""
    if any(v is not None for v in saved(store).values()) or store.get_setting("race.adopted"):
        return False
    store.set_setting("race.adopted", "1")
    if not store.get_setting("race_weather"):
        return False
    save(store, LEGACY["name"], LEGACY["timezone"], LEGACY["lat"], LEGACY["lon"])
    return True


def _valid_zone(name: str | None) -> str | None:
    try:
        return basics.validate_timezone(name or "") if name else None
    except ValueError:
        return None


def event_place(race: Mapping[str, Any] | None) -> dict[str, Any]:
    """What the race's calendar event states: `timezone`, `name`, `lat`, `lon`, each maybe None."""
    race = race or {}
    lat, lon = race.get("geo_lat"), race.get("geo_lon")
    return {
        "name": (race.get("location") or "").strip() or None,
        "timezone": _valid_zone(race.get("tzid")),
        "lat": lat if lat is not None and lon is not None else None,
        "lon": lon if lat is not None and lon is not None else None,
    }


def resolve(store, race: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The race's place with where each part came from (`calendar`, `settings`, `owner`
    for the zone's fallback, or `None`). `complete` is true when the weather can be asked for."""
    event, own = event_place(race), saved(store)
    out: dict[str, Any] = {}
    for part in ("name", "timezone", "lat", "lon"):
        if event[part] is not None:
            out[part], out[f"{part}_from"] = event[part], "calendar"
        elif own[part] is not None:
            out[part], out[f"{part}_from"] = own[part], "settings"
        else:
            out[part], out[f"{part}_from"] = None, None
    if out["timezone"] is None:
        out["timezone"], out["timezone_from"] = basics.current_timezone(), "owner"
    out["complete"] = out["lat"] is not None and out["lon"] is not None
    return out


def timezone_for(store, race: Mapping[str, Any] | None = None) -> str:
    return resolve(store, race)["timezone"]


def calendar_timezone(store) -> str:
    """The zone a calendar or an uploaded plan is read in: the goal race's, as far as it is
    known. Reads the stored race row directly (the race needs this zone to be read at all)."""
    rows = store.query(
        "SELECT tzid, location, geo_lat, geo_lon FROM plan_sessions "
        "WHERE withdrawn_at IS NULL AND kind = 'race' AND plan_id IS NULL AND day >= ? "
        "ORDER BY day, start_local LIMIT 1",
        (date.today().isoformat(),),
    )
    return timezone_for(store, dict(rows[0]) if rows else None)


def offset_hours(tz_name: str, utc_epoch: float) -> float:
    """Hours ahead of UTC in `tz_name` at that instant: 3.0 for Doha, 5.5 for Kolkata."""
    from datetime import datetime, timezone

    moment = datetime.fromtimestamp(utc_epoch, tz=timezone.utc).astimezone(ZoneInfo(tz_name))
    return moment.utcoffset().total_seconds() / 3600.0  # type: ignore[union-attr]


def lookup(name: str, transport: Transport | None = None) -> list[dict[str, Any]]:
    """Places matching `name`, from Open-Meteo's geocoder. Only the name leaves the machine."""
    name = (name or "").strip()
    if not name:
        raise ValueError("type a place to look up")
    url = f"{GEOCODE_URL}?{urllib.parse.urlencode({'name': name, 'count': 5, 'language': 'en', 'format': 'json'})}"
    body = (transport or UrllibTransport()).get_json(url)
    results = body.get("results") if isinstance(body, dict) else None
    out = []
    for r in results or []:
        try:
            lat, lon = round(float(r["latitude"]), 4), round(float(r["longitude"]), 4)
        except (KeyError, TypeError, ValueError):
            continue
        zone = _valid_zone(r.get("timezone"))
        label = ", ".join(str(x) for x in (r.get("name"), r.get("admin1"), r.get("country")) if x)
        out.append({"name": label or name, "lat": lat, "lon": lon, "timezone": zone})
    return out



