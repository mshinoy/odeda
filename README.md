# Odeda

**Your watch shows you what happened. Odeda tells you whether you are on track.**

**[Try the live demo at odeda.run](https://odeda.run)**: three years of synthetic training in Doha, read-only, nothing to install.

Self-hosted analytics for athletes who follow a training plan. It reads the plan you already
have (the calendar from your club or your coach), judges every session against it, and says
plainly where you stand for your race: on plan, behind, and what the finish looks like. Odeda reads and judges your
plan. It also makes labelled suggestions from your own data (a catch-up path, a recovery block,
readiness), but it is not a coach and does not write your plan.

> **Odeda** (ഓടെടാ, say "OH-deh-dah") is Malayalam for **"run, da!"**
>
> *Oodu* is run, and *da* is the little word a Malayali drops on a friend: hey you, mate.
> Put together it is what you say to someone who has just looked at their numbers and is
> not doing enough: go on, keep going.

**What makes it different**

* **It knows your plan.** Sessions judged week by week, today's target steered by the plan, a
  race countdown with a finish range, a taper check and a pacing plan.
* **It knows your routes.** The loops you repeat are found and timed, and a speed profile along
  each shows where you gain and lose, whichever day you went.
* **It is yours.** It runs on your own machine over your own Garmin Connect history, and your
  corrections survive every sync. One deployment is one person's data: no account system, no
  shared database, and nobody else's Garmin password anywhere.

![Today: the day's session, the race countdown with a finish range, and the week against the plan](docs/img/today.png)

*Demo data: the screenshots here come from the synthetic demo instance, not a real account.*

## What you get

| Page | The question it answers |
|---|---|
| **Today** | What is today's session, how ready am I, and how many days to the race? |
| **Train** | Am I on plan? Five tabs: the **Plan** judged week by week (with a catch-up path to race day, a suggestion), the **Race** with a finish range, a pacing plan and the race-morning weather, the **Load** (fitness, fatigue, form), **Garmin**'s own scores beside ours, and the **Trends** over the years. |
| **Activities** | What happened on that run, ride or gym session? Maps, heart-rate zones, splits, the watch's laps against the plan, weather and wind, a 3D flyover with MP4 export, editing, and comparing two to five. |
| **Map** | Where do I go? Your routes clustered into the loops you actually run, segment analysis along each, and a lifetime heat map. |
| **Health** | Am I recovering? Sleep, HRV, resting heart rate, Body Battery, weight and body composition against your own baselines. Lab results you enter, against the lab's range. |
| **Ask** | What does my data say about…? A chat over read-only functions that do the arithmetic, or the same functions for Claude through MCP: [Ask your data](docs/assistant.md). It needs a model key of your own and is left out of the read-only demo. |
| **Gear** | When do these shoes retire? Mileage per pair or bike, with bulk reassign. It sits behind the corner icon, beside Settings. |

Distances, pace, climb and temperature show in kilometres or miles (Settings, Units); metric is the default.

More detail on each: [what it does](docs/features.md).

## A look around

**Train**: the plan judged week by week, with the one session that matters this week.

![Train: on track, adherence, and the week's sessions](docs/img/train.png)

**Map**: a route coloured by how fast each stretch goes, wherever you ran it.

![Map: the Lusail promenade long run coloured by pace, with the list of routes](docs/img/map.png)

**An activity**: answers first, then the map, the kilometres (or miles) and the charts.

![A long run: against the plan, on this route, and the effort](docs/img/activity.png)

**Gym** and **Health**:

![A gym session: exercises, sets and the muscles trained](docs/img/gym.png)

![Health: recovery, readiness and sleep against your own baseline](docs/img/health.png)

## Quickstart

You need [Docker](https://docs.docker.com/get-docker/) and either a Garmin Connect account or
Garmin's own data export (no sign-in at all).

```bash
git clone https://github.com/mshinoy/odeda.git
cd odeda
cp .env.example .env
$EDITOR .env                 # optional: APP_PASSWORD and TZ. Settings can set both later
docker compose up -d
```

Open <http://127.0.0.1:8000>. A new install opens on a short checklist; every step is in
**Settings** (the icon in the corner):

1. **Check the basics:** your time zone and heart-rate limits, and a password if `.env` has
   none. Every load number is worked out from the heart rates.
2. **Bring your data in.** Either **sign in to Garmin** (your password is used once to get a
   token and is never stored; if Garmin refuses the login there is a browser sign-in that always
   works, see [signing in to Garmin](docs/connecting-garmin.md#signing-in-to-garmin)), or
   **upload Garmin's own data export** (Garmin Connect, Account, Data Management, Export Your
   Data; the ZIP arrives by email in a few days). The upload needs no login and no unpacking, and
   you can sign in later to stay current.
3. **Start the sync.** It shows how many requests and how long it will take before you
   commit. It pulls everything back to the start of your account, is safe to stop, and
   resumes where it stopped.

After that the app syncs itself every six hours.

**Just looking around first?** Open the [live demo](https://odeda.run), or run your own copy: set `GA_SEED_DEMO=1` in `.env` before the first start for
three years of synthetic data. Wipe it before connecting a real account, or the two sit
side by side:
`docker compose down && docker volume rm garmin-analytics-data`, set `GA_SEED_DEMO=0`,
then `docker compose up -d`.

No Python or Node on the host, and no database to provision. Without Docker, and the
other ways in (Garmin's data export, `.fit` files, a Fitbit-connected scale):
[getting your data in](docs/connecting-garmin.md) and
[configuration](docs/configuration.md).

## How it works

* **Raw first.** Everything fetched is archived verbatim before it is read, so a better
  parser never means fetching again. `odeda renormalize` rebuilds everything
  derived from it with no network: the daily series, activities, zones, streams, laps, run/walk,
  running dynamics, Garmin scores, watch tags and weigh-ins (`--dry-run` tries it on a copy first;
  routes come back with `odeda backfill --phases derive`).
* **Your edits win.** Garmin's values and yours live in separate tables, and nothing in
  the sync touches yours. Every edit can be reverted to what Garmin said.
* **Routes by shape.** Tracks are compared by the ground they cover, not by their start
  or their name, so a short out-and-back is not swallowed by the longer loop around it.
* **One origin.** A FastAPI backend and a React app served from the same container, over
  SQLite. See [architecture](docs/architecture.md).

## Honest limits

* **The Garmin client is unofficial.** It signs in as you the way the website does. It is
  not a supported API, it may be against Garmin's terms, and it can break without
  notice when Garmin changes something. Upgrading the pin in `requirements.txt` is the
  first thing to try.
* **Garmin may refuse a sign-in from a server.** The browser sign-in is the way around it.
* **Single-user.** There is no multi-user support and none is planned. Run your own.
* **The password is one shared secret with no lockout.** Fine on localhost or a VPN, not
  on an open port. Use a long random password and a reverse proxy if you expose it.
* **The basemap comes from a third party** (CARTO, or Mapbox if you add a token). The rest
  is served from your container.
* **It is young.** It has run for two months against one real account, 500 activities back to
  December 2022. Months of uptime, ARM builds and very large databases are untested.

The full list: [honest limits](docs/honest-limits.md).

## Documentation

| | |
|---|---|
| [What it does](docs/features.md) | Routes, edits, gear and aggregates in detail |
| [Getting your data in](docs/connecting-garmin.md) | Backfill, sign-in trouble, export files, a Fitbit scale |
| [Configuration](docs/configuration.md) | Settings, the command line, backups, running without Docker |
| [Architecture](docs/architecture.md) | The pieces, the data model, security notes |
| [Honest limits](docs/honest-limits.md) | What it cannot do and what can go wrong |
| [Ask your data](docs/assistant.md) | The assistant: MCP for Claude, the chat inside Odeda, its functions |
| [Importing a plan](docs/importing-plans.md) | Bringing a plan in: a pasted table, a calendar, a file |
| [Google Health setup](docs/google-health-setup.md) | Connecting a Fitbit-linked scale step by step |
| [History](docs/history/) | How it was planned and built, and every decision on the way |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Development setup, tests, how work is planned |
| [ROADMAP.md](ROADMAP.md) | Where it is heading |
| [CHANGELOG.md](CHANGELOG.md) | What changed in each release |

FastAPI's interactive docs are at `/docs` on a running instance, behind the same sign-in.

## Contributing

Small and single-tenant on purpose: the fastest change to merge is one that fits that
shape. Start with [CONTRIBUTING.md](CONTRIBUTING.md). If ingestion breaks, the useful
report includes the output of `odeda doctor`, which holds no credentials.

## Licence

MIT, see [LICENSE](LICENSE). Frontend dependencies are installed from npm under their own
licences. The default basemap styles are CARTO's, with OpenStreetMap data, and their
attribution terms apply.

Not affiliated with, endorsed by, or supported by Garmin.
