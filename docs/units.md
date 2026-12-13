# Units: what is stored, what is shown, and what each source sends

**Stored** (the database and every API number, always): metres, seconds, metres per second,
degrees Celsius, millimetres, kilograms. A pace is seconds per kilometre, a wind speed km/h
(that is what the weather service is asked for), a gym lift grams (as Garmin records it).

**Shown** is the person's choice, per measure, in Settings > Basics. Metric and Imperial are
one-click presets; each measure can then be changed on its own. Nothing stored changes when
the choice does.

| Measure | Choices | Metric preset | Imperial preset |
|---|---|---|---|
| Distance | km, mi | km | mi |
| Pace | min/km, min/mi | min/km | min/mi |
| Speed (rides, other) | km/h, mph, m/s, knots | km/h | mph |
| Wind | km/h, mph, m/s, knots | km/h | mph |
| Temperature | °C, °F | °C | °F |
| Climb and height (also stride length) | m, ft | m | ft |
| Rain | mm, in | mm | in |
| Weight (body and lifted) | kg, lb, st | kg | lb |

## One table, two copies, one test

The exact factors live in `frontend/src/lib/unitsTable.json`. `odeda/units.py` (`TABLE`) and
`frontend/src/lib/format.ts` (`UNIT_TABLE`, which imports the file) each use it, and
`tests/test_units_table.py` fails if the Python table differs from the file in a factor, label or
preset. The file also carries hand-worked cases (1 mile = 1609.344 m is 1 mi; 100 °C is 212 °F;
0.45359237 kg is 1 lb; 1 mph is 0.44704 m/s; a knot is 1852/3600 m/s) that both test suites
convert and convert back.

Rules every conversion follows: a stored value is converted once, at the last step, and never
converted back through the display unit; pace is rounded to the whole second first, so 7:59.6 per
mile reads 8:00, never 7:60 (halves round up in both languages); a missing, zero or negative
value reads as a dash; a temperature *difference* uses the scale without the 32.

To add a measure or unit: add it to the JSON and to `TABLE` in `odeda/units.py` (the test names
what differs), then use it from `format.ts` / `units.py` helpers. A new place that prints a number
and then a typed unit is caught by `lib/noHardCodedUnits.test.ts`.

## Where a stored unit is chosen

`app_settings` holds `basics.units` (the preset) and `basics.unit_overrides` (a JSON object of the
measures that differ from it). `GET /api/basics` returns `units` and `unit_choices` (the unit in
force per measure); `PUT /api/units` takes `{"units": "imperial"}` (resets every measure),
`{"measures": {"wind": "kn"}}`, or both. An install saved before this had only `basics.units`, which
reads as the same preset. The browser remembers the choices for the first paint; on the read-only
demo that is the only record.

## What each source sends, and what is stored

Conversion happens in one named place. Helpers are in `odeda/units.py` ("Incoming data"). A value
whose unit is not known is not converted: it is left out and said so.

| Source | Field | Arrives as | Stored as | Converted in |
|---|---|---|---|---|
| Garmin Connect, activity list | `distance` | metres | metres | none needed |
| | `duration`, `movingDuration`, `elapsedDuration` | seconds | seconds | none needed |
| | `averageSpeed`, `maxSpeed` | metres per second | m/s | none needed |
| | `elevationGain` | metres | metres | none needed |
| | `averageHR`, `maxHR` | beats per minute | bpm | |
| | `beginTimestamp`, `startTimeLocal` | epoch ms or text | local text | `norm.iso_local/iso_utc` |
| Garmin Connect, activity details (stream) | `sumDistance`, `directElevation` | metres | metres | none. The descriptors list a `unit.factor` (100 for metres, 1000 for seconds, 0.1 for m/s) that is **not** applied: the values are already in those units, checked on 40 real runs (stream speed over distance/time is 1.04 median). Applying the factor would be wrong. |
| | `sumElapsedDuration` | seconds | seconds | none |
| | `directSpeed` | m/s | m/s | none |
| | running dynamics | ms, cm, % | `gct_ms`, `vert_osc_cm`, `stride_cm`, `vert_ratio` | named in the column |
| Garmin Connect, laps | `distance`, `duration`, `averageSpeed`, `elevationGain` | m, s, m/s, m | same | none |
| Garmin Connect, weight service | `weight` | **grams** | kg | `units.garmin_weight_kg` |
| | `bodyFat`, `bmi` | percent, index | same | |
| Garmin Connect, daily summary | `totalSteps`, `floorsAscended` | counts | counts | `floorsAscendedInMeters` (metres of climb) is never read as floors |
| | `totalKilocalories` | kcal | kcal | |
| Garmin Connect, sleep / HRV / readiness | sleep stages | seconds | seconds | |
| | HRV | milliseconds | ms | |
| Garmin export ZIP (GDPR) | `distance` | **centimetres** | metres | `units.garmin_export_distance_m` |
| | `duration`, `movingDuration` | **milliseconds** | seconds | `units.garmin_export_duration_s` |
| | `elevationGain` | **centimetres** | metres | `units.garmin_export_elevation_m` |
| | `avgSpeed`, `maxSpeed` | read as **mm/s** (unverified) | m/s | `units.garmin_export_speed_mps`, cross-checked against distance / moving time: a value more than 2x away is replaced by distance / time and the max is dropped |
| FIT file (`fitdecode`) | `distance`, `total_distance` | metres (the profile's scale is applied by the library) | metres | none |
| | `speed`, `enhanced_speed` | m/s | m/s | none |
| | `altitude`, `enhanced_altitude`, `total_ascent` | metres | metres | none |
| | `total_timer_time`, `total_elapsed_time` | seconds | seconds | none |
| Google Health (Fitbit) weight | `weightGrams` | **grams** | kg | `units.google_health_weight_kg` |
| | `percentage` (body fat) | percent | percent | |
| Fitbit Takeout export | `weight` | the account's own unit, **kg or lb** with no label | kg | `fitbit_export.looks_like_pounds` votes from weight against BMI; undecidable stays kg; `units.KG_PER_POUND` |
| Open-Meteo, hourly | `temperature_2m`, `apparent_temperature`, `dew_point_2m` | °C (requested) | `*_c` | the request names `temperature_unit=celsius` |
| | `wind_speed_10m`, `wind_gusts_10m` | km/h (requested) | `wind_kmh`, `gust_kmh` | `wind_speed_unit=kmh` |
| | `precipitation` | mm (requested) | `precip_mm` | `precipitation_unit=mm` |
| | all of the above | `hourly_units` echoes the unit | | `weather.check_units` refuses an answer whose `hourly_units` differ, instead of converting |
| Calendar (ICS) and plan text | "7 mi", "7 miles", "8-10 km", `dist=18mi` | the unit written | metres | `plan/parse.py` `_metres_per`; "45 min" is minutes; a bare number is not read |
| Plan table, CSV | `distance_km` column | kilometres | metres | `plan_upload._with_distance` |
| Plan edits in the app | a distance box | the unit on screen | metres | `distanceToMetres` in `format.ts` |
| Mapbox / route files | coordinates | degrees | degrees | |

Tests: `tests/test_units_incoming.py` feeds one real-shaped sample per source and asserts the stored
value.

## Findings from the audit

- **Garmin export speed unit is unverified.** The code and its test fixture read `avgSpeed` as
  millimetres per second, but the fixture is hand-written and this install has no export-sourced
  rows to check against. A cross-check now guards it (above); someone with a real export should
  confirm the unit and drop the guard or the factor.
- **Details descriptors' `factor`** is unreliable metadata (seconds say 1000, but the values are
  seconds). It is ignored on purpose; recorded here so nobody "fixes" it.
- **`floorsAscendedInMeters`** was a fallback for the floor count and would have stored metres as
  floors. No stored row is affected (it never appeared without `floorsAscended`); the fallback is
  removed.
- **A mile's best-effort key is 1609.34**, not 1609.344 (`performance.STANDARD_DISTANCES`). It is an
  identifier stored in `best_efforts.distance_m`, so it is left alone rather than orphaning rows;
  the 0.004 m difference is far below GPS error.
- **Text stored at creation** keeps the unit it was written in (a route called "9.4 km loop"). A plan
  imported from now on is titled in the unit chosen at import.
- **Technical rates keep their unit in the name**: `load_per_km`, `work_kj_per_km`, `watts_per_kg`,
  `slope_s_per_km_per_c` are never rewritten for the assistant, because a plain scale would make them wrong.
