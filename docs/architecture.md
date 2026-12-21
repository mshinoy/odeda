# Architecture, data model and security

How the pieces fit.

```
odeda/          Python package (FastAPI, stdlib sqlite3, no ORM)
  ingest/                  Garmin Connect client, backfill, laps, zones and run/walk,
                           Garmin's own scores, weather, the export ZIP and FIT parsers,
                           the Google Health scale, the plan calendar and plan uploads
  analytics/               load, trends, performance, readiness, routes, aggregates, the
                           plan's judgement and steer, the race forecast, pacing, race
                           weather and review, the catch-up path, the digest
  plan/                    reading a plan: calendar text, tables and rows
  edits/                   overrides, gear and the gym exercise catalogue
  assistant/               the read-only functions, the MCP server and the Ask chat
  db/                      schema.sql, the store and the editable-field registry
  api/server.py            JSON API, session gate, and the built SPA
  api/schemas.py           Pydantic response models → the OpenAPI document
  seed/                    the synthetic data behind the demo
  units.py                 metric/imperial for the text the server writes itself
  ui/                      frontend build output (gitignored)
frontend/                  React 19 + TypeScript 5.9 (strict) + Vite
```

The frontend uses Tailwind v4 and shadcn/ui, TanStack Query for server state,
Zustand for UI state, ECharts for charts, and react-map-gl with deck.gl and turf for
maps, over MapLibre (or Mapbox with a token). Its API types are generated from
the OpenAPI document into `frontend/src/api/schema.ts` (`npm run gen:api`, which builds the
document in-process with `python -m odeda.api.openapi`), and the file is committed so a build
never needs a running backend. Numbers become strings only in `frontend/src/lib/format.ts`;
the API returns values in the units they are stored in (metres, seconds, m/s, Celsius, mm,
kilograms). The units a person chose per measure are read there and in `odeda/units.py`, both
from one table; see [units](units.md).

In production FastAPI serves the build from `odeda/ui/`: `/assets/*` as
static files, and any other non-`/api` GET as `index.html` so client-side routes such
as `/login` work. One origin, so the `ga_session` cookie just works and there is no
CORS.


## Data model

SQLite on a Docker volume. Stdlib `sqlite3`, no ORM.

```
raw_documents          verbatim payloads, deduped on content hash — the source of truth
sync_watermark         where each incremental sync resumes
activities             what Garmin said (a sync rewrites this)
activity_samples       per-sample streams: distance, HR, speed, cadence, altitude, lat/lon,
                       and power and running form where the watch records them
activity_hr_zones      time in each heart-rate zone
activity_laps, activity_workout_steps   the watch's laps and the workout it ran
activity_run_walk      Garmin's typed run and walk splits
activity_running_summary   per-run power and form summaries
activity_weather       weather per outdoor activity (Open-Meteo)
activity_devices, devices  which watch recorded each activity
overrides              what you said, per (activity, field) — a sync never touches it
v_activities           COALESCE(override, garmin_value) — what everything reads
v_activities_included  the same, minus anything excluded from stats — what aggregates read
gear, activity_gear, gear_defaults   gear, its many-to-many assignment, and per-type defaults
gear_service_items, gear_service_log   bike maintenance: what each part needs, and what was done (v18)
routes, route_members  clusters of activities that follow the same path
route_segment_efforts  per-attempt, per-segment splits, cached
gap_paths              a path you drew across a recording gap
sleep, daily_wellness, hrv_daily, fitness, body_composition, body_battery_events   per-day wellness
v_daily                one row per day with everything joined, for the trends
garmin_scores          Garmin's own daily scores, kept apart from Odeda's numbers
hr_zone_settings       Garmin's heart-rate zone setup, one dated row per change
best_efforts           rolling best efforts extracted from sample streams
plan_sources, plans, plan_sessions, plan_links, plan_edits   the plan: where it comes from,
                       its sessions, how they match activities, and your edits to it
sync_status            resumable backfill progress, and the last automatic run
sessions, app_settings session cookies (hashed), the app password hash (PBKDF2), basics
schema_migrations      which schema steps have run
```

Full DDL: [`odeda/db/schema.sql`](../odeda/db/schema.sql).


## Security notes

* `APP_PASSWORD` is stored **only** as a salted PBKDF2-SHA256 hash (240 000 rounds).
  Changing it rotates the hash and signs out every session.
* Session cookies are 256-bit random tokens; only their SHA-256 hash is stored, so a
  copy of the database cannot be replayed as a live session. Cookies are `HttpOnly`
  and `SameSite=Lax`.
* No CORS middleware: the UI is same-origin in production and proxied in development.
* The Garmin token cache lives on the volume at mode 0600, never in an image layer.
* The container runs as a non-root user (uid 10001) with `no-new-privileges`.
* Compose binds the port to `127.0.0.1` by default.
* `.gitignore` and `.dockerignore` both cover `.env`, token caches, databases and
  activity files. `.env.example` is the one deliberate exception.
* There is **no brute-force lockout** on the password — see [Honest limits](honest-limits.md).
