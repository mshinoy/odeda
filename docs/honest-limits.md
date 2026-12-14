# Honest limits

Read this part before you rely on the app. The short list is in the [README](../README.md#honest-limits).

* **The Garmin client is unofficial.**
  [`python-garminconnect`](https://github.com/cyberjunky/python-garminconnect) logs in
  as you through the same SSO flow the website uses. It is not a supported API, it is
  arguably against Garmin's terms of service, and **it can break without notice** when
  Garmin changes something. If ingestion stops working, that is the most likely reason;
  upgrading the pin in `requirements.txt` is the first thing to try.
* **Garmin may refuse to log you in from a server.** See
  [Signing in to Garmin](connecting-garmin.md#signing-in-to-garmin); the browser sign-in is the reliable
  route from a datacenter address.
* **Rate limits are real and undocumented.** A first full backfill of a multi-year
  account issues thousands of requests. Do not run it repeatedly; it is resumable
  precisely so that you do not have to.
* **The basemap is fetched from a third party.** Application code is served from the
  container, but map style and tiles come from CARTO's free basemaps by default, or
  from Mapbox when `VITE_MAPBOX_TOKEN` is set. Point `VITE_MAP_STYLE_LIGHT` /
  `VITE_MAP_STYLE_DARK` at your own style to keep even that local. These are read at
  build time, so rebuild after changing them: `npm run build` locally, or
  `docker compose build` for the image, which takes them as build args from the root
  `.env`.
* **Race-morning weather is a climate until the race is about two weeks away.** Open-Meteo's
  forecast does not reach further, so before that the app shows what that date and hour were
  like over 15 past years, labelled as such. The heat cost on the finish range is your own
  curve carried to the race temperature; it is held back when your runs cannot support it, and
  near 15 °C it leans on few of your runs. It never changes the raw finish range.
* **It is not a coach.** It judges a plan you bring and makes labelled suggestions from your own
  data (a catch-up path, a recovery block, readiness). It does not write your plan, and the
  suggestions rest on a few weeks of your history: read them as arithmetic, not advice.
* **The race's place is only as good as its source.** The time zone, latitude and longitude come
  from the goal race's calendar event (its `TZID`, `GEO` and `LOCATION`) where it states them, and from
  Settings > Race location where it does not. Google Calendar writes a `LOCATION` as text and no
  `GEO`, so most calendars give a name and zone but not a point: set the latitude and longitude once
  in Settings (Look up fills them). A point from the calendar wins over a saved one, which is wrong if
  the calendar's place and the saved name disagree. With no point anywhere the race-morning weather
  says so and is not shown; with no zone anywhere calendars, plan uploads and `import-fit` use your own
  time zone. A race run in a different zone from where you train needs the race zone set for the
  calendar to be read in it.
* **Single-tenant.** There is no multi-user support and none is planned. Run your own
  container.
* **`APP_PASSWORD` is one shared password, not an identity system.** It stops the
  port being wide open. It is not a substitute for not exposing the port.
* **`APP_PASSWORD` has no brute-force lockout.** A wrong guess costs the attacker
  one second and costs you one worker thread; there is no attempt counter and no
  ban. That is adequate behind localhost or a VPN and is *not* adequate on a public
  port. Use a long random password and put a reverse proxy in front if you expose it.
* **Garmin's login errors are passed through verbatim.** They distinguish a wrong
  password from an unapproved device, which is why; upstream puts the URL and status
  in them, not the request body, but that is upstream's behaviour, not something this
  code enforces.
* **Set `TZ`.** The container is UTC unless you say otherwise, and the race
  countdown, the current streak and the 28-day rolling volume are all computed for
  "today" in local time.
* **Re-clustering takes a while.** `POST /api/routes/recluster` starts it in the
  background and answers at once; `GET /api/routes/recluster/status` says where it is. It
  compares every GPS activity against every candidate route — about thirteen seconds for
  five hundred tracks, and it grows faster than linearly, so a long history takes minutes.
  Only one runs at a time, and not while a sync is running.
* **It is young.** Ingestion has run against one real account: on 2026-09-23 it
  pulled 487 activities back to December 2022, with the activity, sleep and GPS-stream
  parsers checked against the real payloads. It has not been run for months on end,
  and long-running stability, concurrent browsers, ARM builds and databases past a few
  hundred megabytes are untested.

## Units

Choosing units changes the display, not the data. Swims stay in metres per 100 m, and gym lifts
keep Garmin's own grams until shown. Names made earlier (a route called "9.4 km loop") keep the
unit they were written in; a plan imported from now on is titled in the unit chosen at that time.
Rates that are named for their unit (`load_per_km`, `watts_per_kg`) are shown as they are. The
server's own sentences (the weekly digest, the race review, the assistant's answers) follow the
choices saved on the install, so on the read-only demo, where the choice is kept in the visitor's
browser, those lines stay in the demo's own units. The Garmin export's speed unit is unverified
against a real export (see [units](units.md)).
