# Configuration, CLI and running it

Settings, commands, backups and the no-Docker route.

## Configuration

**Three of these can be set in Settings instead:** the time zone, resting and maximum heart
rate, and the password. A value saved there wins over `.env`, survives restarts, and "Back to
the defaults" returns to what `.env` says. Changing heart rate recomputes the stored load for
every activity, offline. Editing `APP_PASSWORD` in `.env` afterwards still rotates the password,
because only a *changed* environment value overrides the one chosen in Settings.

Backend settings are documented in [`.env.example`](../.env.example). The ones that matter:

| Variable | Default | Notes |
|---|---|---|
| `APP_PASSWORD` | *(empty)* | **Set this.** Empty means no authentication at all. |
| `GA_COOKIE_SECURE` | `0` | Set to `1` when behind HTTPS. |
| `GA_SEED_DEMO` | `0` | `1` generates synthetic data on first start. |
| `GA_DEMO` | `0` | `1` makes the instance a read-only demo: every change is refused, there is no sign-in, and a banner says the data is synthetic. Use it with `GA_SEED_DEMO=1` for a public demo. |
| `GA_HR_REST` / `GA_HR_MAX` | 52 / 187 | Used by TRIMP and zone maths. |
| `GA_RIDE_TO_RUN` | `0.6` | Share of a ride's heart-rate load that counts toward a missed long run, as running; `0` counts rides for nothing. |
| `GA_SEX` | `male` | `male` or `female`, for the heart-rate-based load formula. |
| `GA_AUTO_SYNC_HOURS` | `6` | Hours between automatic syncs; `0` turns them off. |
| `GA_SESSION_DAYS` | `30` | How long a sign-in lasts. |
| `GA_PLAN_ICS_URL` | *(empty)* | The training calendar's secret iCal address, subscribed to at start when nothing is subscribed yet. Settings or `odeda plan subscribe` do the same. |
| `GA_SEED_MONTHS` | `40` | How many months of synthetic data `GA_SEED_DEMO=1` makes. |
| `GA_PUBLIC_PORT` | `8000` | The host port `docker-compose.yml` publishes. |
| `GA_CACHE_WARM` | `1` | `0` stops the Map's heatmap being recomputed in the background after the data changes. |
| `GA_FITBIT_REDIRECT_URI` | the Google guide's address | The redirect address registered for the Google Health sign-in; see [Google Health setup](google-health-setup.md). |
| `GOOGLE_HEALTH_CLIENT_ID` / `GOOGLE_HEALTH_CLIENT_SECRET` | *(empty)* | The Google Cloud client for the scale; see [Google Health setup](google-health-setup.md). |
| `TZ` | `Etc/UTC` | Your IANA zone. Anything anchored on "today" needs it. |

There is deliberately **no** `GARMIN_EMAIL` / `GARMIN_PASSWORD`. Credentials are
exchanged for a token and discarded.

Frontend settings are read by Vite at dev or build time. Locally they live in
[`frontend/.env`](../frontend/.env.example); for the Docker image, put the three map
settings in the root `.env`, where `docker-compose.yml` forwards them as build args:

| Variable | Default | Notes |
|---|---|---|
| `VITE_API_URL` | `http://127.0.0.1:8000` | Where the dev server proxies `/api`. |
| `VITE_MAPBOX_TOKEN` | *(empty)* | Set to use Mapbox styles. It is a public token and ends up in the bundle — restrict it by URL in your Mapbox account. |
| `VITE_MAP_STYLE_LIGHT` / `VITE_MAP_STYLE_DARK` | CARTO positron / dark-matter | MapLibre style URLs. |


## Units

Settings > Basics > Units has a Metric / Imperial preset and one choice per measure: distance,
pace, speed, wind, temperature, climb and height, rain, weight. The preset sets all of them; each
can then be changed (miles with °C, wind in knots, weight in stone). It is stored with the other
basics and changes only how numbers are shown: everything is kept in metres, seconds, Celsius and
kilograms. Metric is the default. Via the API: `PUT /api/units` with `{"units": "imperial"}` for
the preset, `{"measures": {"wind": "kn"}}` for one measure; `GET /api/basics` returns `units` and
`unit_choices`. The factors and what each data source sends are in [units](units.md).

## CLI

```
odeda login          authenticate with Garmin Connect (once)
odeda login --signin-url / --ticket    browser sign-in, when Garmin refuses the above
odeda backfill       pull EVERYTHING back to the start of the account
odeda backfill --estimate    size the job before starting it
odeda sync           incremental pull (--full to re-walk the window)
odeda renormalize    rebuild everything derived from the raw archive, no network (--dry-run: on a copy)
odeda laps           the watch's laps and the workout plans they followed (--reparse: no network)
odeda cluster        (re)group GPS activities into routes
odeda import-zip     load Garmin's official data-export ZIP
odeda import-fit     load .fit files (clock from the race's time zone; --tz-offset overrides)
odeda import-fitbit  load a Fitbit data export from Google Takeout (no credentials)
odeda fitbit connect|sync|status|disconnect   the Google Health (Fitbit) scale, see google-health-setup.md
odeda plan subscribe|sync|status|unsubscribe  the training calendar (an iCal address)
odeda plan-check FILE   read a plan file and say what it makes of it, writing nothing
odeda weather        look up weather for outdoor activities that have none (Open-Meteo)
odeda race-weather   the goal race's weather: typical for the date, or the forecast when in reach
odeda digest         last week against the plan, in a few lines
odeda backup DIR     one zip with the database and course files
odeda mcp            the assistant's read-only functions over a pipe (see assistant.md)
odeda seed --reset   synthetic data for demos and tests
odeda serve          run the API and the built UI
odeda doctor         environment and data status (no credentials printed)
odeda report         today's readiness, load and race outlook
```

Inside Docker: `docker compose exec app odeda doctor`.

To back up what cannot be fetched again, press **Download backup** in Settings, or from the
command line:

```bash
docker compose exec app odeda backup /data      # writes /data/odeda-backup-<date>.zip
```

The zip holds `garmin.db` (every Garmin response ever fetched, and every edit you made),
your course GPX files, and a `MANIFEST.json`. **It does not hold your Garmin or Google
sign-in tokens**, on purpose: a backup is a file people keep in cloud folders, and it should
not also be the key to an account. After restoring, sign in again in Settings.

To restore into a fresh install, stop it, unzip into the data directory, then start it:

```bash
docker compose down
docker run --rm -v garmin-analytics-data:/data -v "$PWD":/backup alpine \
  unzip -o /backup/odeda-backup-2026-11-26.zip -d /data
docker compose up -d
```

A copy of the whole volume, tokens included, is still the way to move the same install to
another machine:

```bash
docker run --rm -v garmin-analytics-data:/data -v "$PWD":/backup alpine \
  tar czf /backup/garmin-backup.tar.gz -C /data .
```

Keep a backup somewhere other than the machine that runs Odeda.


## Running without Docker

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && pip install -e .

odeda seed --reset      # ~3 years of synthetic data, no account needed
odeda serve             # API on http://127.0.0.1:8808
```

`serve` also serves the built UI from `odeda/ui/`. That directory is a
build artifact, not source: build it with `cd frontend && npm ci && npm run build`.
Without it, every non-API page answers 503 with that hint, and the API works as
normal. For frontend development see [CONTRIBUTING.md](../CONTRIBUTING.md).

For a real account: `odeda login`, then `odeda backfill`.
