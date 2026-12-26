# Plan

What is next, and what is left after the MVP.

## The MVP is what is built

Everything done up to 2026-11-09 is the MVP: phases 0 to 15, all approved, recorded in
[`docs/history/PLAN-HISTORY.md`](docs/history/PLAN-HISTORY.md). It is a self-hosted analytics app over one person's
Garmin history, and it already does this:

- **Syncs itself** from Garmin, the Google Health scale and the training calendar, every six hours.
- **Today:** the day's session, readiness and sleep, the race countdown with a finish range and race-morning form, this week and last week by day, and the weeks of kilometres against the plan.
- **Activities:** cards and a table, with maps, HR zones, splits, gym sessions, editing that a sync never overwrites, and comparing two to five.
- **Routes and the map:** loops clustered by ground covered and timed by the lap, segment analysis, a lifetime heatmap.
- **Health and Trends:** sleep, HRV, resting HR, Body Battery, weight and body composition back to 2014, records, streaks and year over year.
- **Plan:** the calendar read and judged, session by session.
- **Gear:** mileage, retirement and bulk reassign.

The history file also holds the **Rules**, **How to work on a task** and every earlier task
card. Those rules still apply. Read them before changing anything.

## How work moves

Nothing is built without a row here. Every piece of work goes through the same four places:

1. **Idea → [`FUTURE.md`](FUTURE.md).** Anything not yet decided: the *why*, what it would take,
   and what would trigger building it. Nothing here is scheduled.
2. **Decided → this file.** When the owner says "build this", it becomes a phase with task rows
   (ID, task, status, depends on) and a checkpoint. The idea leaves a pointer in FUTURE.md and
   its detail is not copied. A piece too big for a table (a redesign, a launch) gets its own
   plan file, like [`docs/history/REDESIGN.md`](docs/history/REDESIGN.md), linked from the phase, with `- [ ]` tick boxes
   for its steps; this file still has one row per step, and the row's status is the truth.
3. **Working → keep the row current.** One branch per task, from `main`. The status goes to
   `in progress (<branch>, <date>)` when it starts, and to `done` in the same commit as the work.
   Update the phase count in the status table. A question for the owner is a row under Open
   decisions; a choice made is a row under Decided.
4. **Shipped → the record.** A release adds a [`CHANGELOG.md`](CHANGELOG.md) entry. Finished
   phases move to [`docs/history/PLAN-HISTORY.md`](docs/history/PLAN-HISTORY.md) when this file gets long. Work that is
   dropped or put off goes back to FUTURE.md (or Parked, below) with the reason.

**The rule: whenever code is touched, `PLAN.md` is touched in the same commit.** The task's row
changes status (`in progress`, then `done`), the phase count follows, and the snapshot at the top
changes when something the owner would notice has changed. A commit with no row to update means
there was no task: add the row first. A git hook enforces this (`.githooks/pre-commit`; enable it
once per clone with `git config core.hooksPath .githooks`; `SKIP_PLAN_CHECK=1` for a commit that
changes no behaviour). Pure documentation commits need nothing extra.

If the owner asks for something directly, add its row first, in the same commit as the work.
A task has one home: T94 is a task here, and FUTURE.md only points to them.
Verify the snapshot at the top of this file whenever a phase changes.


This file is the tracker. Agents pick tasks from the tables below and update them in the
same commit as the work; the owner reads them to see what is done. `git log -p PLAN.md`
is the history.

**Post-MVP.** Every phase below is new work on top of a working app. None of it blocks using
the app, and the order is the owner's to change.

**Versions.** The MVP is `v0.1.0`. A release is cut whenever the owner says, using the
steps under Versions in `CONTRIBUTING.md`, and each phase that ships adds a changelog entry.

**Safety copies.** Before a risky change to the live database a session may keep a copy named
`garmin.db.bak-before-<what>-<YYYYMMDD>` next to it (see `CONTRIBUTING.md`); the app's own backup is
the normal restore point. Delete a copy a week after the change, delete by exact name, keep at most two.

**One branch per task or phase**, named for the work, from `main`, merged and deleted
when approved. Work one thing at a time: the box has four CPUs and 7.6 GB, shared with the running app.

## Where things stand (13 Dec 2026)

`main` is `v0.3.0` plus everything merged since (see the Unreleased list in `CHANGELOG.md`); the
last tag is `v0.3.0` (19 Nov 2026). Nothing is in progress on a branch. The repository
is public (github.com/mshinoy/odeda) and the demo is live at odeda.run.

**Built and in the app:**
- **Year recap** (32): a video of a year's runs, rides and walks, or any of them, in six styles (two with city names, one with optional real maps), to post.
- **MVP** (`v0.1.0`, phases 0 to 15), the tidy-up (16) and the data defects (19).
- **Today** (17, 21): the day's session and what became of it, readiness and sleep, the race countdown
  with a finish range and the race-morning weather, this week and last week by day, the weeks of
  kilometres against the plan, a banner when a sync source keeps failing or the Garmin login lapses,
  the named plan driving the numbers, and Garmin's ask for tonight's sleep. A day with one session done and one missed is green, not red (T172), and the weekly-km chart scrolls in time (T173).
- **Train** (17, 26, 30): Plan, Race, Load, Garmin and Trends. The plan steers (verdict, this week, the
  road to race day, a catch-up path to race day that is labelled a suggestion), a session can be edited,
  and a plan can be brought in as a pasted table, a calendar, a file or several plans at once (28).
- **Race prep** (20): the pacing plan, the taper check, the missed-long-run warning, the race-morning
  weather and what heat costs on the finish range (T169), and a review for three weeks after a race
  (T81). The review has never shown on real data, since no race has happened yet.
- **Weekly digest** (21, T85), **backup** (21, T84), **weather and wind** (22, T94, T169), **plan rules** (23),
  **flyover and video export** (24), **activity page additions** (25).
- **Assistant** (29): read-only functions over the data (31 of them), as an MCP server for Claude and as the
  Ask page. T148, a plan drafted from your history, is not started.
- **Fenix 8** (30): a complete sync (laps, zones, run/walk), running power and form, Garmin's own scores
  beside ours, sleep need, which watch recorded what, and Garmin's heart-rate zone settings with their history (T159).
- **Units** (T170): kilometres or miles, with a few server-worded paces still per kilometre
  (`docs/honest-limits.md`).
- **Page redesign** (18): Map and Routes as one page, Health and Trends as cards, Settings as cards,
  every page in the card style; T68 (the activity page) was approved on 2026-12-10.
- **Dev preview** (T174, D36): one port (:5173) switched to one session at a time with `scripts/dev-preview.sh`, on a fresh copy of the prod data.
- **Publishing** (27, 31): README and docs, screenshots, the rename to Odeda, CI, demo mode, the demo at
  odeda.run kept current, Garmin-export upload, `SECURITY.md` and launch-post drafts (none posted).

**Left to build** (none blocks using the app): T148 (above), and the open questions the T171
pull request lists. Nothing is left from the redesign.

**Shelved or set aside:** weight against calories (`FUTURE.md` section 25: needs a daily food intake);
sending the weekly digest to the owner (`FUTURE.md` section 19, set aside 2026-12-10).

**Waiting on the owner:** nothing is open in Open decisions. Chores that are the owner's: a dedicated,
URL-restricted Mapbox token for `deploy/demo/.env`, Cloudflare analytics for the demo (T164 step 1),
and renewing the Google Health sign-in, which lapses every 7 days while the Google app is in Testing.

**Direction beyond that** is in [`FUTURE.md`](FUTURE.md): grow the open-source project first (D29).

## The date that matters

**Doha Half Marathon, Friday 15 January 2027, 07:35.** On 13 Dec 2026 that is 33 days away. The Race
tab gives the finish range and the Plan tab the catch-up path from where the last weeks left things;
the numbers change with every run, so they are not copied here. Anything that helps the training
happen comes before anything that makes the app nicer.

## Suggested order

1. **Phase 16**: tidy and ship what is built. *Done.*
2. **Phase 19**: the data defects. *All done (T88 dropped).*
3. **Phase 20**: race prep. *All four done.*
4. **Phases 17 and 18**: the nav and the page redesign. *Done; T68 was approved 2026-12-10.*
5. **Phase 21**: platform. *All four done.*
6. **Phase 27**: ready to publish. *All 29 rows done; the checkpoint is waiting for the owner.*
7. **Phases 28 to 31**: plans from any source, the assistant, the Fenix 8 and the launch. *All done except
   T148 and the owner's Cloudflare click (T164 step 1).*
8. **Next**: nothing is scheduled. Candidates, in no order: a plan drafted from your history (T148),
   what the cleanup's open questions decide, and the ideas in `FUTURE.md`.

## Status

**Task statuses:** `todo` · `in progress (<who>, <date>)` · `done` · `blocked: <why>` ·
`needs decision: <question>`

**Checkpoint statuses:** `open` · `ready for review` · `changes requested` · `approved`

| Phase | Checkpoint | Done |
|---|---|---|
| 16 Tidy and ship | P: `approved` | 3 / 3 |
| 17 The nav and the pages it points to | Q: `ready for review` | 6 / 6 |
| 18 Page redesign | R: `approved` | 5 / 5 (T70 dropped) |
| 19 Data defects | S: `approved` | 6 / 6 (T88 dropped) |
| 20 Race prep | T: `open` | 5 / 5 |
| 21 Platform | U: `open` | 4 / 4 |
| 22 Weather and wind | V: `approved` | 6 / 6 |
| 23 Plan rules | W: `approved` | 2 / 2 |
| 24 Flyover and video export | X: `approved` | 3 / 3 |
| 25 Activity page additions and dev setup | Y: `approved` | 4 / 4 |
| 26 The Plan page: steer, and change the plan | Z: `approved` | 8 / 8 |
| 27 Ready to publish: the README and docs | AA: `ready for review` | 29 / 29 |
| 28 Bring your own plan, further | AB: `open` | 2 / 2 |
| 29 Assistant over your data | AC: `open` | 5 / 6 (T148 todo) |
| 30 Fenix 8 | AD: `open` | 11 / 11 |
| 31 Launch, and what followed | AE: `open` | 14 / 16 (T164 step 1 is the owner's) |
| 32 Year recap | AF: `ready for review` | 10 / 10 |
| 34 Night sprint in the app | AH: `ready for review` | 1 / 1 |

### Phase 16 — Tidy and ship · Checkpoint P: `approved`

| ID | Task | Status | Depends on |
|---|---|---|---|
| T61 | Mark checkpoints L to O approved in `docs/history/PLAN-HISTORY.md` (the owner reviewed them) | done | — |
| T62 | Rebuild the main container from `master` and verify it on the real data | done | — |
| T63 | The plan strip logs "two children with the same key" (dates 2026-11-09, 2026-11-13): fix the key | done | — |

### Phase 17 — The nav and the pages it points to · Checkpoint Q: `ready for review`

Today replaced Status. The nav is still Today, Plan, Activities, Map, Health, Trends. The
design groups it as **Today, Train, Activities, Places, Body**, so there is less to scan.

| ID | Task | Status | Depends on |
|---|---|---|---|
| T64 | Train: the plan, training load, the race and the performance trends in one page. Built as one nav entry with four tabs at `/train`: Plan, Race, Load (training load and gym, moved from Today) and Trends (all five Trends cards) | done (2026-11-16) | — |
| T65 | Places: the map and the routes in one page, routes as a side sheet on the map. It keeps the name **Map** (D34). The Map and Routes page is built (routes list on the right, the chosen route on the map, heat map when none is chosen) | done (merged 2026-11-15; the Places nav entry is T67) | — |
| T66 | Body: health, sleep and weight in one page. Decided 2026-11-16: it stays as **Health**. The page already holds Recovery (sleep, HRV, resting heart rate, Body Battery, readiness), Body (weight and body composition) and Activity level | done (nothing to build; D34) | — |
| T67 | The nav, the routes and their redirects (`/status` stays working); Trends folds into Train. The nav is now Today, Train, Activities, Map, Health. `/plan`, `/race` and `/trends` redirect to `/train`, `/train/race` and `/train/trends`, keeping their query | done (2026-11-16) | T64, T65, T66 |
| T112 | The Load tab on Train in the card style: Training load and Gym this week each a card with a question (they were bare panels moved from Today) | done (2026-11-16) | T64 |
| T113 | The Gear page in the card style: one Gear card holding the add and retired controls and the items, then the Default gear card | done (2026-11-16) | T73 |

### Phase 18 — Page redesign · Checkpoint R: `approved`

The brief is ease of retrieval: the answer first, the working one click away, and no wall
of information. Today is the pattern: a few numbers, then what it means.

The plan for Map, Routes, Health and Trends is [`docs/history/REDESIGN.md`](docs/history/REDESIGN.md). Those four were
merged on 2026-11-15; Settings and the Plan page followed in Phase 26.

| ID | Task | Status | Depends on |
|---|---|---|---|
| T68 | Activity page: answers first (plan, route, effort / volume), then the map beside the kilometres, one chart, the rest one click away. Run, cycle and strength sessions (each exercise against last time) | done (approved by the owner 2026-12-10) | — |
| T69 | Map: filters as chips, no empty native date pickers, Routes as a real control. Done with T72: type and dates are chips on the Map | done (2026-11-29) | T65 |
| T70 | Plan: the sticky weekday header covers the top of the week above it; read the week as a column like Today. Superseded by T105 and T107, which replace the grid | dropped: superseded by T105 and T107 | — |
| T71 | Health: one big number per metric with a sparkline, detail on click. Built as three cards (Recovery, Body, Activity level) with the last reading when today's has not synced | done (merged 2026-11-15) | T66 |
| T72 | One control style: the type and date filters are chips on Map, Activities and Trends (type chips; All time, 30 days, 90 days, This year, Last year, and a Custom range that opens already holding dates, so no empty pickers). The short native selects in dialogs and the sort and gear selects stay native on purpose: the browser's own picker is the most usable for a short flat list | done (2026-11-29) | — |
| T73 | Card depth, the page and card contrast, and the text sizes on every page, not only Today. Done so far: Today, Activities, Map, Health, Trends (five cards), Plan and Settings. Race, Compare and Gear restyled and merged 2026-11-16 | done | — |

### Phase 19 — Data defects · Checkpoint S: `approved`

Approved 2026-11-16 for what is done. T87 was picked up afterwards and is done; T88 is dropped (D33).

Seen on the real data on 2026-11-09. Each one shows a wrong or meaningless number.

| ID | Task | Status | Depends on |
|---|---|---|---|
| T74 | A ride's map draws a straight line across the bay. It was a recording gap, not a GPS jump: the watch paused for 28 minutes and resumed 7 km away. No line is drawn across a gap, on the activity page, the compare map and the cards | done | — |
| T75 | Trends shows "Average pace 15:08 /km, mixed sports". Pace only means something for one sport; it is a dash until a sport is chosen | done | — |
| T76 | Year over year shows "+14,153%" and "+16,767%" against a near-empty first year. No change is shown against a year with fewer than 12 activities | done | — |
| T86 | A gap on a ride is drawn dashed along the path your other rides took between its two ends, with the speed it implies and a note saying it is a guess and not in the totals. Step 1 of 3 | done | T74 |
| T87 | Draw the missing path yourself: on a ride with a recording gap, **Draw the path** under the map lets you click the way you went; the path is kept (`gap_paths`, one row per gap, told apart by the gap's last recorded second) and replaces the estimate, solid in the map's own style and labelled as yours. **Remove my drawing** brings the estimate back. Never counted in distance, heart rate, load or best efforts (D33). `PUT` and `DELETE /api/activities/{id}/gaps/path`; refused on the demo. Step 2 of 3 | done (2026-11-29) | T86 |
| T88 | Optionally count an estimated stretch in the ride's totals, with its effect on heart rate, load and best efforts shown first. Step 3 of 3 | dropped: decided 2026-11-15, totals use the recorded data as is (D33). Snapping to roads is an idea in `FUTURE.md` | T86 |
| T77 | Sleep: Garmin gives no sleep score, and some nights have no recording. Today says how many of the last seven nights were recorded and leaves a gap for each missing one. (Health still to do, with T71) | done | — |

### Phase 20 — Race prep · Checkpoint T: `open`

| ID | Task | Status | Depends on |
|---|---|---|---|
| T78 | Race-day pacing plan at `/race`: per-km splits that add up to a target (the finish range's fast, likely or slow end, or typed), a gentle first km, 5 s per turn, even or negative. Turns come from a course GPX in `<data dir>/courses/<race date>.gpx`. Flat: no hills | done | — |
| T79 | Taper check: the last weeks of planned running against the peak week, and where the plan as written leaves form on race morning. A popup on the race card | done | — |
| T80 | A missed or short long run says so on Today, with what it costs on race day (a rule of thumb, usually seconds), and what the next one is | done | — |
| T81 | A post-race review on Today for three weeks after a race: the result against the finish range kept before the start (the last forecast made before race day is saved each time the forecast is served, since a fresh forecast would already know the result), how far from the likely time and whether inside, faster or slower than the range, then a rule-of-thumb recovery block (a day per 3 km raced, the first third with no running, then easy runs sized from the last four weeks). A race with no kept projection still gets the result and the block. `GET /api/race/review` | done (2026-11-29) | — |

### Phase 21 — Platform · Checkpoint U: `open`

| ID | Task | Status | Depends on |
|---|---|---|---|
| T82 | Re-clustering in the background, not in the request: `POST /api/routes/recluster` starts it and answers 202 at once, `GET /api/routes/recluster/status` gives `idle`, `running`, `done` (with the counts) or `error`; one at a time, refused with 409 while a sync runs, and the automatic sync waits for it. About 13 s for 500 tracks and it grows faster than linearly | done (2026-11-29) | — |
| T83 | Say when a sync source keeps failing or the Garmin login lapses: the automatic run counts how many runs in a row each source has failed (`failures`, `failing_since`) and flags a lapsed Garmin session (`needs_signin`); a banner above every page says so, at once for a lapsed login and after two failed runs in a row for any other source, with what to do and a link to Settings | done (2026-11-26) | — |
| T84 | A backup button in Settings: one zip with the database (which holds the raw archive and every edit), the course files and a manifest, made with SQLite's online backup so a sync running at that moment cannot tear it. Sign-in tokens are left out on purpose. `GET /api/backup`, `odeda backup [path]`, restore steps in `docs/configuration.md`; refused on the demo | done (2026-11-26) | — |
| T85 | A weekly digest: the last finished Monday-to-Sunday week against the plan in a few lines (run km of planned, sessions done, long run, what was missed, weight average against the week before, resting HR and HRV). `GET /api/digest`, `odeda digest`, and a Last week card on Today. Built on demand from the synced data, so it is always current after a sync; pushing it (email, notification) is not part of this | done (2026-11-29) | — |

### Phase 22 — Weather and wind · Checkpoint V: `approved`

Approved 2026-11-16 for what is done. T94 was built afterwards, with the owner's go-ahead.

Source: **Open-Meteo** (D26), no key, hourly, free for personal use. Fetched once per
activity, stored, never re-asked. Steps run in order, one branch (`weather`).

| ID | Task | Status | Depends on |
|---|---|---|---|
| T89 | Store it: an `activity_weather` table (temperature, feels-like, humidity, dew point, wind speed and direction, gusts, rain, cloud) averaged over the activity's hours at its start point, and an Open-Meteo client behind a fake-able transport, with tests | done | — |
| T90 | Fetch it: backfill every outdoor activity with GPS in one batch, then each new activity in the six-hourly sync. Recent hours use the forecast API's past days, older ones the archive; a failure is recorded and retried, never raised | done | T89 |
| T91 | Wind against the route: the headwind or tailwind share of each segment (heading against the wind), and an activity total | done | T89 |
| T92 | The activity page: a weather chip (31 °C, humid, 14 km/h from the NW) with the working in a popup | done | T90 |
| T93 | On the map: a wind arrow and weather readout, and "Headwind" as a fifth colour-by with its own legend | done | T91, T92 |
| T94 | Weather analytics: a card on Trends, **Heat and your pace**, from your own runs of 3 km or more with weather looked up. A regression of pace and of heart rate on temperature and on dew point, controlling for how long the run was and when it was (fitness drifts over months), with the standard error; nothing is claimed without 20 runs, an 8 °C spread of weather and a slope 2 standard errors from zero. It says the cost per degree above 15 °C, the median pace and heart rate by temperature band, and each warm run gets a **weather-adjusted pace** (what it would have been at 15 °C, only ever faster, never for a run at or below 15 °C) shown in the weather chip's popup. `GET /api/weather/effect`. On the real data: about 2.8 s/km per °C (t 8.8), heart rate barely moving | done (2026-11-29) | T90 |

### Phase 23 — Plan rules · Checkpoint W: `approved`

Merged 2026-11-14. Recorded here because the plan's numbers changed.

| ID | Task | Status | Depends on |
|---|---|---|---|
| T95 | While a named plan (Higdon's) is on, its number is the day's target, over the club's and the owner's own; a `GA:` hint, an event stating its own distance, and a race still win (D27) | done | — |
| T96 | A ride on a long-run day pays off part of a missed long run | done | T80 |

### Phase 24 — Flyover and video export · Checkpoint X: `approved`

Merged 2026-11-14 and 2026-11-15. Ideas not built are in `FUTURE.md`.

| ID | Task | Status | Depends on |
|---|---|---|---|
| T97 | A 3D flyover of an activity (drone shot that swoops to follow, route shown once crossed) with a replay readout of distance, speed and heart rate, up to 25x | done | — |
| T98 | Mapbox Standard as the base map, with its 3D buildings and a satellite choice (D28) | done | — |
| T99 | Export the flyover as an MP4: length picker, 24 fps, several maps drawing frames at once, encoding while drawing, hardware encoding where available. About 38 s for a 60 s HD vertical video | done | T97, T98 |

### Phase 25 — Activity page additions and dev setup · Checkpoint Y: `approved`

Merged 2026-11-12. Extends the activity page redesign (T68).

| ID | Task | Status | Depends on |
|---|---|---|---|
| T100 | Laps: a structured workout's intervals, as the watch timed them | done | T68 |
| T101 | Workouts: every step against its plan, and steps for workouts without rests; adherence to the plan | done | T100 |
| T102 | Routes are coloured blue to red, not shades of one blue | done | — |
| T103 | Dev: Vite allows tailnet hosts, and api-dev's port is published for a built UI | done | — |

### Phase 26 — The Plan page: steer, and change the plan · Checkpoint Z: `approved`

The page's job is one question: **will this plan get me to the Doha Half on 15 Jan 2027 in
shape, and what do I do this week to stay on it?** Today it is a 22-week grid that reports on
the past. It should steer, and it should let the owner change the plan, or replace it with an
uploaded one, without leaving the page.

How the plan works now, because it decides how change can work: the plan is a Google
Calendar read over a private iCal address (`ingest/plan_ics.py`). The app never writes to
it. Each session is a `plan_sessions` row keyed by calendar `uid` and `recurrence_id`; a
session that leaves the feed is stamped `withdrawn_at` and kept, so a finished week is always
judged against what was asked at the time. So:

- **Edits live in the app, on top of the calendar**, in their own table that a sync never
  overwrites (the same idea as activity edits). The calendar stays as it is.
- **An uploaded plan is a second kind of source** next to the subscribed address. It takes
  over from a chosen day; earlier weeks keep the plan they were judged against.

Order: T104 first (everything on the page reads it), then the page (T105 to T107), then the
change area (T108 to T110), then verification (T111). One branch per task, from `main`.

| ID | Task | Status | Depends on |
|---|---|---|---|
| T104 | The steering answer, `GET /api/plan/steer`: weeks to race, ahead / level / behind (kilometres run over the last 28 days against the plan, as the race forecast does, D21), this week's key session, and at most two things at risk (a skipped long run, a run of missed days), each with one plain suggestion | done | — |
| T105 | The Plan page, top: the verdict card (one sentence plus adherence, peak week, fitness it implies), then **This week** with the seven days large and readable, then a lighter **Next week** | done | T104 |
| T106 | The road to race day: planned weekly kilometres as a line from now to race day (build, peak, taper), finished weeks filled in, the race-day projection at the end | done | T104 |
| T107 | History: past weeks as one compact row each (the week's date, a bar of done against planned, km, a strip of seven dots for the days). Opening a row shows the week's detail with Link, Ignore and "Let the matcher decide" as today | done | T105 |
| T108 | Change a session: move it to another day, change its distance, skip it, or add a session of your own. Kept in a `plan_edits` table, shown as "edited", never overwritten by a sync, and one click to undo | done | — |
| T109 | Upload a plan: an `.ics` file or a CSV (`date, title, distance`) becomes a new plan source. A preview shows what it will add and from which day before anything changes. `POST /api/plan/upload` | done | D30, D31 |
| T110 | A **Change the plan** area on the Plan page: Upload, Edit a week, and which source is live. Settings keeps the calendar address and the plan start date | done | T108, T109 |
| T111 | Verify on the real data (the plan, the race countdown, an uploaded test plan removed afterwards), tests for each rule, then rebuild prod | done (on prod 2026-11-15; an upload was previewed on the real data, not applied) | T104 to T110 |

### Phase 27 — Ready to publish: the README and docs · Checkpoint AA: `ready for review`

The README was written for someone who already knew the project and was out of date (old nav, no
Train page, no screenshots). It is now a short front page; the detail moved to `docs/`. First-run
ideas are in `FUTURE.md` section 15.

| ID | Task | Status | Depends on |
|---|---|---|---|
| T114 | Rewrite `README.md` as a short front page (what you get per page, the quickstart through Settings, how it works, honest limits) and move the detail to `docs/` (features, getting your data in, configuration, architecture, honest limits) with no content dropped | done (2026-11-16) | — |
| T115 | Screenshots for the README: Today, Train, Map, an activity, a gym session and Health, taken from the demo instance (synthetic data, nothing personal) into `docs/img/`; the README shows them | done (2026-11-17) | T122 |
| T116 | A faster first run (`FUTURE.md` section 15, ideas 1 and 2): a Basics card in Settings for the time zone and the heart-rate limits (saved in the database, `.env` stays the default, a heart-rate change recomputes the stored load), a Password card (choose or change it, needs the current one), and a first-run checklist on Today while there are no activities | done (2026-11-16; on dev, prod not rebuilt) | T114 |
| T117 | Tidy the repo root (`FUTURE.md` publishing step 3): the history documents (`PLAN-HISTORY`, `DECISIONS`, `REVIEW-2`, `SPEC`, `REDESIGN`) move to `docs/history/`, the Google Health setup guide to `docs/google-health-setup.md`; every link and mention updated, no content changed. The root keeps the README, `PLAN.md`, `FUTURE.md`, `CHANGELOG.md`, `CONTRIBUTING.md` and the licence | done (2026-11-17) | T114 |
| T118 | Scrub personal detail from the tree (`FUTURE.md` publishing step 2): the real Garmin activity IDs (12, replaced by fake ones in the same order) and the neighbourhood and venue names tied to the owner\'s own routes, in the history documents and in test fixtures. Left in place on purpose: the club and race names in the calendar fixtures, the synthetic seed landmarks, and the default heart rates. The real GPS coordinates in seven test files are not done | done (2026-11-17) | T117 |
| T119 | A bug-report issue template (`FUTURE.md` publishing step 9): asks for what happened, the output of `doctor`, and how Garmin was signed in to. Blank issues stay on, so questions and ideas still work. CI (step 8) is deferred until the repository is public and takes pull requests | done (2026-11-17) | T118 |
| T120 | Rename the project to **Odeda** (Malayalam, \"run, da!\"; `FUTURE.md` section 13): the Python package (`garmin_analytics` to `odeda`), the command (`odeda`), the image and container names, the UI title, the licence holder, the README and docs. **Kept on purpose** so installs keep working: the Docker volume name `garmin-analytics-data`, the `GA_` settings prefix, the `ga_session` cookie, the `~/.garminconnect` folder, and the old `~/.local/share/garmin-analytics` folder when it already holds data. History documents and old changelog entries keep the old name. The GitHub repository is renamed to `odeda` too | done (2026-11-17; on dev and prod, repository renamed) | T119 |
| T121 | Sharpen the README opening around the settled positioning: analytics for athletes who follow a plan, judged against the plan they already have; not a coach. Adds what the name means (with the Malayalam spelling and a pronunciation) and three differences (the plan, the routes, owning the data) | done (2026-11-17) | T120 |
| T122 | A realistic demo instance for screenshots and a later hosted demo: the seeder gives every strength session real exercises, sets, reps and weights (its own random source, so the rest of the history is unchanged) and makes the Sundays one and three weeks before the end outdoor rides on a known route; `scripts/demo-plan.py` loads a neutral half-marathon plan (Doha, 15 Jan 2027) through the ordinary plan upload. The instance runs as the container `odeda-demo` on `127.0.0.1:8002` with its own volume `odeda-demo-data`, backed up in `~/garmin-work/backups/demo/` | done (2026-11-17) | T120 |
| T123 | The demo uses real tracks instead of generated squiggles: `odeda/seed/real_routes.json` holds twelve recorded routes (runs along the Lusail promenade, the Corniche and West Bay; rides to Lusail and Aamal), exported from a live install with anything within 2 km of the owner's home dropped. The seeder lays its synthetic runs onto them. Demo instance reseeded and the README screenshots retaken | done (2026-11-18) | T122 |
| T124 | CI on GitHub: `.github/workflows/ci.yml` runs the backend tests, the frontend type check, lint, tests and build, a Docker build and a gitleaks scan on every pull request. Free once the repository is public; nothing to deploy and no secrets | done (2026-11-19) | T123 |
| T125 | Demo mode: `GA_DEMO=1` makes an instance read-only. A middleware refuses every non-read request under `/api/` with a 403 and a plain reason (by method, so routes added later are covered; the plan-upload preview, which only reads, stays open). No sign-in, `demo` on `/api/config`, and a banner on every page. The step before hosting a public demo | done (2026-11-19) | T124 |
| T126 | The demo is hosted at odeda.run: `deploy/demo/` has a compose file (the read-only demo and an nginx edge), the edge config (a refuse-by-default host check, a per-visitor rate limit, a 64 KB body cap) and notes. Cloudflare in front: a proxied AAAA record to the machine's IPv6 address (the free plan always uses port 443 and the IPv4 one belongs to another site), Full (strict) with an origin certificate made from a locally generated key | done (2026-11-19) | T125 |
| T127 | Demo polish: on a demo the footer says "Synthetic demo data" and the date range instead of a red "Garmin not connected" and a Sync button that fails; Settings leaves out the cards that cannot work (Garmin, Fitbit, sync, password) and says why; each seeded ride has its own pace (from a separate random source, so the rest of the history is unchanged), so "faster than last time" has something to say. The demo reseeded and the README screenshots retaken | done (2026-11-19) | T126 |
| T128 | The demo shows Mapbox maps without the token in the page: `VITE_MAPBOX_PROXY` sends every map request to this site, and the demo's nginx edge adds the token on the server, allows only map paths (checked on the path as sent, dots and encoded slashes refused), and limits per visitor and overall what costs credits (a map starting, a static image). Needs a Mapbox token to deploy; Google Maps is added to `FUTURE.md` (section 22). README screenshots retaken from the live demo | done (2026-11-19) | T127 |
| T129 | Laptop screens look like the browser at 90%: the root size is 14.4 px up to 1440 wide (easing to 17 px on large displays, 15 px on phones) and the page padding grows from 32 px to a fluid 24–48 px (`clamp(1.5rem, 4vw, 3rem)`) in the header and the page body; the 1480 px cap is unchanged, so 27-inch screens look the same | done (2026-11-19) | T128 |
| T130 | Today and Train name the plan driving the numbers, whatever it is: a published plan the week notes name ("Higdon Novice 1 · week 5 of 12",) takes precedence, and with none the calendar's own name is shown. `GET /api/plan` gains `active_plan`; the plan's own name, read from the note's header, is now the voice whose number is quoted (`<name> says/prescribes/asks`), not only Higdon; each upcoming session in the week list shows its distance, and the Today card adds what the plan asks for that day (distance and easy or long run) | done (2026-11-24) | T129 |
| T131 | Weeks in the aggregate view (weekly totals and the biggest-week record) are real ISO weeks, Monday to Sunday: SQLite's `%W` made a week 0 of the days before a year's first Monday and cut the week of New Year in two (Dec 28 to Jan 3 read as two light weeks) | done (2026-11-26) | T130 |
| T132 | The Today card drops its "Today" label: the date line above already says it, and the label stays only for a rest day ("Rest day · next, Tue") | done (2026-11-27) | T131 |
| T133 | Once today's session has an outcome the Today headline says what became of it ("Done · 10.2 km", "Short · 5.0 km of 9.7 km") with the session's name above it, instead of "Today's sessions are done" | done (2026-11-27) | T132 |
| T134 | The frontend build passes again: two test files still built the sync source without the fields T83 added, which failed `tsc -b` and so the Docker build; found when redeploying. Tests only | done (2026-11-27) | T133 |
| T135 | The app starts again: merging T81 over T85 left a conflict marker in `odeda/api/schemas.py`, so both containers crashed on import. Markers removed; every file is now checked for leftover markers after a rebase | done (2026-11-29) | — |
| T136 | The weekly digest stops being a card of its own: Today's Last week column already shows the days, so only what it cannot show (weight against the week before, resting HR and HRV) goes under it, as `notes` on `GET /api/digest`. Session titles are trimmed in the digest's missed line | done (2026-11-29) | — |
| T137 | Plans brought up to date: the weight-against-calories idea is shelved as FUTURE §25 and a ROADMAP line (it needs a daily food intake, which Odeda does not have), and the status text, FUTURE and ROADMAP now say the digest and the post-race review are built | done (2026-11-29) | — |
| T138 | All the plan documents brought up to date: `PLAN.md` status (29 Nov), race countdown, suggested order, what is left; T70 marked dropped; `FUTURE.md` gets a table of where every idea stands and the publishing, demo and first-run sections say what is done; `ROADMAP.md` marks the demo and the post-race review as in | done (2026-11-29) | T137 |
| T139 | Fewer chip rows in the Map panel: the type chips show All types and the four most common, the rest sit behind a **More (n)** popover, and a chosen rare type is always shown so the filter in force is never hidden. Same on Activities and Trends | done (2026-11-29) | T72 |
| T140 | The decisions from the bring-your-own-plan discussion written into `FUTURE.md` section 24 (the calendar as baseline, the plan as the main focus, sports the plan does not cover still judged from the calendar, bring your own table, safe import, fit the plan to the owner's week, take over from next Monday), with what a real Higdon table showed the parser lacks. No code | done (2026-11-29) | T139 |
| T141 | Follow a plan from a pasted table (bring your own plan, slice 1): paste a weeks-by-Monday-to-Sunday table (Higdon's, in km or miles) on the Plan page; a preview shows where every day lands, every cell it could not read, the goal race and what the calendar stops being judged for; it takes over from the next Monday. The plan is a record (`plans`; its sessions are `plan_sessions` rows with `plan_id`) that is the main focus: for the sports it covers the calendar's sessions in its window are set aside and the plan's are judged, a ride on a cross day is the cross session, and every other sport is still judged from the calendar, which returns after the plan or when it is stopped. Fit-to-my-week reads your usual week from the calendar (Higdon Novice 1 lands Fri long, Mon and Tue runs, Wed and Sat cross, as it does for the owner). New in the parser and judging: `or cross` (a cross session counts), `cross` (any ride, swim or walk, judged on time), `Rest or easy run` (optional), races with their distance, a plan's own goal race (a tune-up is never the goal and is optional), and weekly run km no longer counts a run-or-cross done as a ride or an optional session (a tune-up race on offer is owed nothing). A column that only holds optional runs (`Rest or easy run`) has its own role and is placed last, with a plain note. The preview says that weeks before the takeover day keep the calendar's numbers, and offers one click to take over from the plan's first week instead, which judges the earlier weeks against the plan too. `GET/POST /api/plan/table`, `POST /api/plan/table/preview`, `DELETE /api/plan/table/{id}`; the demo may preview but not follow. Checked on a copy of the real data: week 1 falls on 26 Oct so week 5 is 23 to 29 Nov, as in the owner's notes | done (2026-11-29) | T140 |
| T142 | The fit to the owner's week is the same every time: the usual week was read by picking one sport per weekday from a set, so a Monday holding a run and a gym session (the owner's real calendar) came out as run in one process and gym in another, and the plan was laid out differently on dev and on prod (found when applying it). A weekday now keeps every sport that is on at least half its days, a day with a run is a run day whatever else is on it, the gym days are kept to avoid separately, and a one-off ride no longer makes a ride day. Tested under every hash seed and any row order | done (2026-11-29) | T141 |

### Phase 28 — Bring your own plan, further · Checkpoint AB: `open`

Slices 2 and 3 of the plan from any source (`FUTURE.md` section 24); slice 1 is T141 above.

| ID | Task | Status | Depends on |
|---|---|---|---|
| T143 | More ways to bring a plan in, and sessions that are not distance runs (bring your own plan, slice 3, and the measures of slice 2): a file with a row per session (`week,day,session`, or `sport,amount,unit`), a dated file from a training site (ISO dates, the unit named in the column), a **Choose a file** button, an **Edit as a table** grid on the Plan page, and `odeda plan-check` for a plan converted from a PDF. A cell can hold several sessions (a swim and a run; a bike then a run, a brick), swims are judged in metres and rides by time, two sessions of one sport on a day are added with a warning, and a dated file keeps its own days. Documented in `docs/importing-plans.md`. Not built: load or TSS targets, several plans side by side (T144) | done (2026-12-01) | T142 |
| T144 | Several plans at once (bring your own plan, slice 2): a plan for other sports (a strength plan) runs beside the one already followed instead of replacing it, while a plan for the same sports still replaces it from the day it takes over. Each plan is judged on its own sports, each can be stopped on its own, Today names them together, and the Plan page lists every plan followed. A strength session needs no amount. Not built: load or TSS targets | done (2026-12-01) | T143 |

### Phase 29 — Assistant over your data · Checkpoint AC: `open`

The functions, the MCP server and the Ask page (`FUTURE.md` section 23, `docs/assistant.md`). T148 is not started.

| ID | Task | Status | Depends on |
|---|---|---|---|
| T145 | Assistant over your data, step 1: the functions it may call (`odeda/assistant/tools.py`): ten read-only tools over the analytics the pages use (overview, weekly summary, personal bests, a distance's best effort by year, two periods side by side, heat effect, load, a body or recovery measure by month, activity search, plan status). Each returns finished numbers with their source, validates its arguments, never raises and never writes. Tried against a copy of the real data. Not reachable from anywhere yet | done (2026-12-01) | T144 |
| T146 | Assistant step 2: the same functions as an MCP server (`odeda mcp`, `odeda/assistant/mcp.py`), so Claude (Code, Desktop) can answer questions over your data with no key in Odeda. It talks over a pipe the AI app starts, opens no network port, and opens the database read-only so a write fails. Written against the standard library; tried end to end over a pipe on a copy of the real data. Connect with `claude mcp add odeda -- docker exec -i odeda odeda mcp` after a redeploy; see `docs/assistant.md` | done (2026-12-01) | T145 |
| T147 | Assistant step 3: **Ask**, a chat page inside Odeda over the same functions. Provider settings (Anthropic; the OpenAI-style API for OpenAI, Gemini, OpenRouter, Ollama, LM Studio and others), the key held server-side in a private file a backup does not copy and never sent to the page, a plain line on what leaves the machine, a read-only database connection, bounded conversations and an hourly cap, each answer listing the functions it looked at, no assistant on the public demo. Both wire formats tested against a local fake model server. Not tried against a live model yet | done (2026-12-01) | T146 |
| T148 | Assistant step 4: draft a training plan from your own history (a marathon, say) in the row format of `docs/importing-plans.md`, checked by code (weekly ramp, a long run that builds then tapers, the race on the last day) and imported through the same preview. Needs `docs/honest-limits.md` reworded: it drafts for you to review, it does not coach | todo | T147 |
| T149 | Assistant step 5: **the detail behind a question**. Sixteen more read-only functions so the assistant can answer analytical questions with numbers the code has checked: one run in full (`activity_detail`: splits in moving time, pacing, decoupling, zones, weather, plan session, and what the athlete came into it with), its intervals (`activity_intervals`: laps judged against the watch's workout targets, ported from the page's `adherence.ts`; and, for a run with no workout recorded, the faster and slower stretches read from the speed stream), `interval_history`, `similar_activities`, `activity_series` and `hr_zone_mix` (any measure by week to year, filtered to one distance or effort), `recovery_detail`, `readiness_now`, `body_trend`, `race_outlook`, `plan_upcoming`, `gear_status`, `routes_summary`, `habits`, and for what none covers `describe_data` + `run_query`, one SELECT behind SQLite's authorizer (reads of listed tables only, no positions, time and row limits). Prompted by the first live question, which could not say whether intervals were followed because no function read laps or the stream. Km splits moved to `analytics/detail.py` so the page and the assistant share them | done (2026-12-02) | T147 |
| T157 | **Ask answers formatted, in a bubble.** The answer showed raw markdown (asterisks, dashes) with no bubble; headings, lists and bold now render, each answer in a card opposite the owner's bubble | done 2026-12-03 | T147 |

### Phase 30 — Fenix 8 · Checkpoint AD: `open`

The owner got a Fenix 8 on 2026-12-02 (decided the same day). T159, the last row, is done (2026-12-14), and with it T161's zone-coloured heart rate.

| ID | Task | Status | Depends on |
|---|---|---|---|
| T150 | **Fenix 8, step 1: a sync that is complete.** The Sync button and the automatic sync both fetch the watch's laps, the workout it ran and the HR zones for every activity that lacks them (today only the automatic sync and `odeda laps` do, so every run since 27 Nov has none and the assistant could not judge an interval). Backfill those runs from the archive's gaps. A status line says how many activities still lack laps. Found 2026-12-02 after the Fenix 8 arrived | done 2026-12-02 | T149 |
| T151 | **Fenix 8, step 2: the running data it records.** Parse and store, raw-first and reparsable from the archive, per-second power, ground contact time, vertical oscillation and ratio, stride length, impact load, stamina and grade-adjusted speed (stream), and per-activity power, normalized power, ground contact, vertical oscillation, stride length, training load, training-effect label, power time in zone and body-battery change (summary and laps). Runs from the Forerunner leave these empty and the pages say so rather than show zero. Activity page gets a Power and form panel and the metric toggle gains power, ground contact, bounce and stride; the assistant's `activity_detail`, `activity_series` and `run_query` read them. Per-second impact load is stored but Garmin gives no total for it in the list, so the weekly impact figure is Garmin's running tolerance (T154), not a sum of ours | done 2026-12-03 | T150 |
| T152 | **Fenix 8, step 3: analytics on the new data.** Efficiency (pace per watt at the same heart rate) over months, form fade inside a run (ground contact and vertical oscillation first half against last), power-judged intervals beside the pace and heart-rate ones, and stamina drop per run. Each ranks against the athlete's own history and says how few Fenix runs there are while there are few | done 2026-12-03 | T151 |
| T153 | **Run/walk analysis.** Fetch Garmin's typed splits (run, walk, stand) for every run, new and old (they exist on Forerunner runs too), store them, and show per run the count, typical length and pace of the run and walk stretches and how they drift. Read against the Higdon run/walk sessions to answer "was I faithful" without a recorded workout; the assistant gets `run_walk` and `run_walk_history`. Found on real runs: Garmin's detection cuts slow running (7:30 /km and slower) into many short stretches (a recorded 4:00 / 1:00 session came back as 27 runs of about a minute), so the panel hides when the watch's own laps exist, uses no verdict words, and says so; the assistant is told to trust recorded laps | done 2026-12-03 | T150 |
| T154 | **Garmin's own numbers beside ours.** Fetch and keep as daily series training readiness (score and its factors), endurance score, running tolerance, load balance against its targets, race predictions, running threshold power, heat acclimation and fitness age. A **Garmin** tab under Train sets Garmin's race predictions (a year of daily history, one request) against your actual bests and Odeda's projection, its readiness and factors beside Odeda's score, its load balance against its target ranges, and the other readings; the assistant reads the same through `garmin_scores`. Garmin's history exists only where it kept it (race predictions a year, load balance back years, readiness and endurance score from the Fenix). SpO2 and HRV stay off until Garmin returns data for them | done 2026-12-03 | T150 |
| T155 | **Sleep need and recovery cost.** Store sleep need, the ideal bedtime window and sleep alignment, and body-battery events with their feedback. Today shows Garmin's ask for tonight, the Garmin tab sets it against last night and lists the Body Battery events (the run page already shows what the run cost, from T151); `run_query` can read both tables | done 2026-12-03 | T154 |
| T156 | **Two watches in one history.** Tag every activity and day with the watch that recorded it (device id and name, from the archive), mark the switch on trend charts, and flag comparisons that cross it (wrist heart rate, VO2max and load can read differently). The assistant states it when an answer spans both (`activity_series` and `similar_activities`). A watch counts as a switch when it has at least 10 activities or is the watch of the latest one, so a week on a borrowed watch in 2023 is not marked. Found on real data: the earlier watch is a Forerunner 245 Music | done 2026-12-03 | T150 |
| T158 | **Fix: sync status errored in the laps step.** `/api/sync/status` rejected the `laps` cursor phase added in T150; found when starting the first real Sync after the Fenix deploy | done 2026-12-03 | T150 |
| T159 | **Garmin zone settings, with their history.** Fetch `/biometric-service/heartRateZones/v2` (method, max and resting heart rate, lactate threshold heart rate, zone floors, whether resting auto-updates) on each Sync and keep a dated row whenever it changes, so Odeda shows which zones each run used and how the threshold moves. Try the current sign-in first (same service as the other biometric calls); the official Personal API answers it with a key, so use that only if the current sign-in is refused. Found 2026-12-03: the account is on heart rate reserve, max 188, resting 53 (auto-update off), threshold 163, floors 121/134/148/161/175, unchanged since Nov 2023. The assistant can read it (`garmin_scores`) | done 2026-12-14: `hr_zone_settings` (schema v17) gets a dated row whenever a sync finds the setup changed (`odeda/ingest/hr_zone_settings.py`); Train > Garmin shows the zones and the threshold's history, the activity's zones chip says which heart rates each zone covered that day, and `garmin_scores` returns `heart_rate_zones`. Only the current sign-in is tried; the Personal API with a key is not built (a refusal is logged and the sync goes on) | T150 |
| T160 | **Run and walk panel like Garmin Connect's, in colour.** Run time and walk time totals, and a step chart over the session (run lower, walk higher) with a legend, in the run orange and the lightest zone blue from the design tokens, instead of a black and grey strip | done 2026-12-03 | T153 |
| T161 | **Along the run: red heart rate, one grain, visible tab.** Heart rate drawn red (was blue); heart rate shown raw as recorded (2 s on the Fenix), power and form lightly smoothed (10 s), pace smoothed over three minutes; the chosen tab stands out as a white pill, and the buttons stay put when the tab changes. Zone-coloured heart rate waits for T159 (zone floors): drawn since T159 (2026-12-14), in the zone colours with the zone's heart rates beneath the chart | done 2026-12-03 | T151 |

### Phase 31 — Launch, and what followed · Checkpoint AE: `open`

Publishing the demo and the project, then the catch-up path, race-morning weather, miles, and the cleanup. T164 step 1 is the owner's Cloudflare click.

| ID | Task | Status | Depends on |
|---|---|---|---|
| T162 | **A done optional session shows green.** On the week list, a day whose only session was optional (a race, an easy spin) stayed grey after it was done; it now turns green, and a skipped optional one still stays neutral. `todayView.ts`. | done |
| T163 | **The demo stays current.** `scripts/demo-refresh.sh` reseeds the demo into a scratch volume so its newest activity is today, loads the plan, then swaps it in (a few seconds down). `scripts/demo-plan.py` now rolls with today (four weeks done, a half marathon eight weeks ahead) instead of fixed November dates. Host cron runs it every other day at 04:00 (`~/garmin-work/logs/demo-refresh.log`). Live demo reseeded to 2026-12-04 | done (2026-12-04) | T126 |
| T164 | **Know who visits odeda.run.** Step 1: turn on Cloudflare analytics for the zone (visitors, page views, countries, referrers; no cookies, no code, no banner), the owner's click in the Cloudflare dashboard. Step 2: the edge logs the real visitor address (`CF-Connecting-IP`) and the path in a log format of its own, and `scripts/demo-stats.py` summarises the logs on this machine (`deploy/demo/logs/`, 90 days, rotated by `demo-refresh.sh`; `--exclude-ip` leaves out your own visits): unique visitors and page views per day, top pages, referrers, with bots, the health check and `/mapbox/` and `/assets/` requests left out. Nothing leaves the machine and no cookie is set. In-app events (which tab people open) only if the logs prove too coarse | step 2 done (2026-12-04); step 1 is the owner's Cloudflare click | T163 |
| T165 | **Upload your Garmin export in the app** (FUTURE §6, step 1). Settings has an "Import your Garmin export" card: choose the ZIP Garmin emailed, it uploads as the raw request body (not multipart; streamed to a file in the data folder, 6 GB cap, refused if it is not a ZIP), is read in the background with a files-read progress count and a plain result (activities, sleep, HRV, daily stats, weigh-ins, files skipped), and the upload is deleted afterwards. Reading an export twice adds nothing. Refused on the demo, which holds no one's data (D29). `PUT /api/import/garmin-export`, `GET /api/import/garmin-export/status`. Left: the first-run card (T116) does not yet offer this beside Connect Garmin, linking the export's FIT files for per-second detail, and tests against real exports | done (2026-12-06) | T164 |
| T166 | **Launch preparation.** README says Garmin's export is a way in with no sign-in; `docs/launch.md` holds drafts for Show HN, r/selfhosted and r/Garmin / r/running (none posted); `SECURITY.md` (reports go through a contact-only issue, since private vulnerability reporting is not enabled on the repository) and a pull request template added. Also fixed two tests that read the real clock (`test_a_taper_reaches_race_morning_fresher_than_today`, `test_seeded_store_produces_a_plausible_curve`) and failed once enough days had passed. Left, for the owner: a timed cold start on a clean machine, a code of conduct, a container image on GHCR, enabling private vulnerability reporting, and the posting itself | done (2026-12-06) | T165 |
| T167 | **Fixed: "All time" on Activities.** `ActivityFilters` passed the store's 30-day range as the chip's "all time", so choosing it kept the last 30 days. It now passes none, so All time is no date bound and the default view lights "30 days". Same PR: the filter bar is one row (search, Type, Dates and Filters menus) with removable chips and Clear all, and the list pages 100 at a time. `scripts/dev-idle-stop.sh` (cron, every 2 hours) stops the dev servers after 2 idle hours. Tests in `datePresets.test.ts` and `listState.test.ts`. | done (2026-12-08) | T69 |
| T168 | **A catch-up path to race day** (decided with the owner in the brainstorm chat, 2026-12-10; `FUTURE.md` section 26). A card on Train's Plan tab, labelled a suggestion, that says what to run each remaining week to be ready for the goal race from where the athlete actually is. Rules decided: (1) it is recalculated every week from what was really run (last 7 and 28 days), so running more than asked moves the later weeks up; (2) the weekly total follows a fixed ramp of about +10% a week; (3) the long run has its own, steeper build and is never asked to go past the plan's own long run; (4) a jump bigger than about +15% a week shows a warning and never blocks; (5) when the ramp cannot reach the plan's weekly totals before race day it says so plainly, with the figure it can reach, instead of quietly under-delivering; (6) the sessions that matter most (the long run) and the ones that cost little to skip (the "or cross" days) are named; (7) it moves the plan's own sessions and distances and never invents sessions, and it shows its own progress line so it does not contradict "behind" and the adherence figure. Same numbers readable by the Ask chat and the MCP tools. Honest limit stays: a suggestion from the data, not coaching or medical advice (`docs/honest-limits.md`). Deadline: useful only before 2027-01-15. Built: `odeda/analytics/catchup.py`, `GET /api/plan/catchup`, the Plan tab's CatchupCard (beside the road to race day), the `catchup_path` assistant/MCP function. Fixed ramp +10% a week from the higher of the 28-day average and the last 7 days (owner chose this 2026-12-13, so the path never asks for less than was just run; the `above_path` warning is gone); long run +15% a week from the longest run of 28 days, capped at the plan's; race week is the plan's own; a path week is never above the plan's; the plan's own runs are scaled to fit and none is invented. Left: a personal ramp limit once there is a long unbroken run of training | done (2026-12-10) | T130 |
| T170 | **Miles as well as kilometres** (FUTURE §16), one branch, one PR, one row per layer. Storage stays metres, seconds and Celsius; only the display changes, metric stays the default The catch-up card (T168) follows the unit too. | done (2026-12-10, PR #52) | T116 |
| T170a | **The setting.** `basics.units` (metric or imperial) in `app_settings`, on `GET /api/basics` and `PUT /api/units`; a units store the app reads at start (remembered in the browser for the first paint; on the read-only demo the browser's choice is the only record); a Units toggle in the Basics card | done (2026-12-10) | T170 |
| T170b | **One seam.** `lib/format.ts` reads the unit: distance, pace, speed, climb and temperature (`formatTemperature` gives °F), plus `distanceValue`/`paceValue`/`speedValue`/`elevationValue` for chart axes; frontend files audited for literals ("km", "/km", "km/h", "°C", metres); activity splits and the race pacing table are a mile long on imperial (`?split=mile`, `split_m`); `odeda/units.py` for the server side | done (2026-12-10) | T170a |
| T170c | **The backend's own words.** Digest text, race-review lines and recovery block, readiness notes, record labels and the assistant follow the saved unit: tool results are converted and renamed (`miles`, `pace_s_per_mile`, `temp_f`), the Ask prompt says miles, a mile split replaces a km split. API numbers stay metric and the page words them (weather bands give `lo_c`/`hi_c`). Names stored at creation (a route's "9.4 km loop", a plan's imported title) are left as written | done (2026-12-10) | T170a |
| T170d | **Plans in miles.** The calendar parser (`odeda/plan/parse.py`) reads "7 mi", "7 miles", "3.5-4 mi" and `dist=18mi` beside km (the table parser already did); a bare number stays what it was, and "45 min" is still minutes | done (2026-12-10) | T170 |
| T170e | **Docs.** README, features and configuration, CHANGELOG, FUTURE §16 | done (2026-12-10) | T170 |
| T169 | **Race-morning weather and what it costs on the finish range** (FUTURE §4). The goal race's weather for its start hours (07:00 to 09:59 local, Doha), in two modes: **typical for the date** (Open-Meteo archive, same date ±3 days over the last 15 years: median temperature with a cool-to-warm spread, dew point, humidity, wind; labelled "not a forecast") and the **real forecast** once the race is within 15 days (labelled with its fetch time; a forecast older than 48 h falls back to typical). Kept in `app_settings`, fetched by the existing automatic sync step (`odeda race-weather` does it by hand), never on read, never on a demo (a fixed stand-in is shown). Cost: the T94 heat curve (s/km per °C above 15) times the race temperature and 21.1 km, shown beside the finish range as "Weather adds about X on top" / "No heat cost expected", never folded into the raw range (D21); held back, with the reason, when the curve is. `GET /api/race/weather`, a card on Train > Race, a line on the Today race card, assistant function `race_weather`. On the real data: 15.6 °C typical (13.6 to 20.1), about 35 s | done (2026-12-10) | T94 |
| T174 | **The dev preview: one port, one session at a time** (D36). `scripts/dev-preview.sh <worktree \| branch \| session \| main>` points the Vite UI and the dev API at that checkout's `frontend/` and `odeda/` (compose mounts `${DEV_SRC:-.}`; the default still serves the main checkout), recreates both, waits until healthy and prints the `:5173` link, the branch and the data copy time; `status`, `stop` and `--keep-data` (keeps a data task's transformed copy). Each switch takes a fresh copy of prod: a snapshot made inside the prod container (SQLite online backup, prod only read) into `~/.cache/odeda-preview/seed`, which `api-dev` mounts read-only; **no prod volume is mounted in the dev API any more**, it has no tokens and cannot sync. A branch's own lockfile triggers `npm ci` into the shared modules volume. A corner note in the dev UI only (`VITE_PREVIEW_BRANCH`) and a Preview line on the sessions board say what is on the port; `dev-idle-stop.sh` watches the previewed worktree; `scripts/dev-preview-check.sh` checks a running preview. CONTRIBUTING: no session starts its own dev servers. `:8444` should point at `:5173` (one `sudo tailscale serve` command, for the owner). | done (2026-12-13), PR open | T103 |
| T172 | **A half-done day is green, not red.** The week list tinted the whole day red when any session was missed. Rule (`todayView.ts` `dayTone`, `sessionTone`): the tile is red only when every counted session (not optional, not ignored, not still to come) was missed and no optional one was done; otherwise amber if any was short or a run on a rest day, else green. So done + missed is green, done + short amber (a judgement call), short + missed amber. A missed session shows red on its own outcome words (a skipped optional one stays neutral). The Plan tab's week card already colours per session; its history calendar dot still shows the day's worst verdict. | done (2026-12-13), PR open |
| T171 | **Cleanup and docs reconcile.** A review of the whole tree by area, then: dead code removed (the PR lists each removal), two small bugs fixed (the Garmin sign-in check counted the Google Health token file; the Today strip and Settings read the Garmin status under one cache key in two shapes), the catch-up lines and the road card follow the unit setting, and every plan and doc brought up to date with the code. Findings that need the owner are listed in the PR, not guessed. | done (2026-12-13) | — |
| T176 | **Retire `GA_RAW_DIR` and `raw_archive/`** (D42). Remove the setting and its wiring: `config.py`, `backup.py`, `api/openapi.py`, the Dockerfile, both compose files, `docker/entrypoint.sh`, `deploy/demo`, the scripts, `.gitignore`/`.dockerignore`, the tests and the docs. Leave any existing `raw_archive` folder untouched on disk; make restore and backup tolerate an old backup that holds a `raw_archive` entry; remove the empty folder only with this change, since `config.py` recreates it on every start. Nothing is lost: the folder is empty on prod and dev. | done | 2026-12-14 |
| T177 | **The race's place and time zone from the goal race** (D43). Take the place and time zone from the goal race's own calendar event where it states one, with a Settings field to set the race location when the calendar does not say. The race-weather card (T169), the forecast, the plan upload and calendar defaults (`RACE_TIMEZONE`) and the `import-fit` time offset read it. No behaviour change for the Doha race. Built: `odeda/race_place.py` resolves each part (name, zone, latitude, longitude) from the goal race's event (`TZID`, `GEO`, `LOCATION`, kept on `plan_sessions`, schema v17), then Settings > Race location (`race.*`, with an Open-Meteo place lookup), then, for the zone only, the owner's own zone. The weather card and its fetch, the calendar sync and plan upload (their clock) and `import-fit` (offset from the zone at the file's start; `--tz-offset` still overrides) read it. With no place at all the card says so rather than guessing. An install that already holds Doha weather keeps Doha as its saved place (one-time `adopt_legacy`), so Doha is unchanged. | done (2026-12-14) | T169 |
| T178 | **`renormalize` rebuilds everything derived from the raw archive** (D44). Today it covers the daily endpoints and the activities; `derive` adds running dynamics, Garmin scores and watch tags; `runwalk.reparse` is not called by either; samples, laps, zones, run/walk and body rows are not rebuilt. Wire them all in, with tests, and make the command safe to try on a copy first, since it rewrites derived data (never run on prod without a backup). Done: it now also rebuilds zones (and trimp), samples, laps and workout steps, run/walk, running dynamics, Garmin scores, watch tags, HR zone settings, body rows from all four sources and best efforts; `--dry-run` runs it on a temp copy and prints row counts before and after; docs updated. Routes stay with `derive`. Also fixed: the daily rebuild took snapshots in no order, so a partial-day answer could win (found on a copy of the real data, which now rebuilds to identical values apart from the laps' stride). | done (2026-12-15) | — |
| T179 | **Bike maintenance: per-part service tracking on gear** (D47, FUTURE §17 grown up). Service items per gear item (chain, cassette, tyres, brake pads, cables, wheels, drivetrain clean, ...), each with an interval in km and/or days, a last-done date and odometer, a next-due calculation from the item's tracked distance, status ok / due soon / overdue, a service log (date, odometer at service, part, note, optional cost), chain wear logged as a measurement, a road-bike template (short intervals for dusty Doha), warnings on the Gear page, on Today and in the assistant (`gear_status`, `service_due`) and MCP tools. Schema v18. Prod's own bike gets items only if the owner agrees. | done (PR #64, 2026-12-21) | T159 |
| T175 | **Units per measure, and every conversion proved** (FUTURE §16). The single Metric/Imperial switch (T170) becomes a preset over eight measures (distance, pace, speed, wind, temperature, elevation, rain, weight), each overridable in Settings > Basics. Storage stays metres, seconds, m/s, Celsius, mm and kilograms. One PR, one row per part | done (2026-12-13), PR open | T170 |
| T175a | **The table and the setting.** `odeda/units.py` `TABLE` (measure -> allowed units -> exact factor) and `frontend/src/lib/unitsTable.json` (the shared copy, with hand-worked cases); a test on each side fails if the Python or TypeScript table drifts from it. `basics.units` stays the preset, `basics.unit_overrides` holds each measure that differs; `GET /api/basics` gives `unit_choices`, `PUT /api/units` takes a preset and/or `measures`. An install saved by T170 reads as the same preset, nothing lost. Imperial now also means pounds for weight. Settings > Basics shows the preset and one row per measure; the page remembers the choices in the browser (the old single value still reads as the same preset) | done (2026-12-13) | T175 |
| T175b | **The gaps T170 left.** Server-worded paces, the assistant's keys (`weekly_km_*`, `km_min`), weather, the Ask prompt, digest, race review, catch-up and race weather cards, and weight (kg only before) follow the choice per measure; every `km`/`kg`/`°C`/`km/h` literal in `odeda/` and `frontend/src/` audited. Done so far: interval and lap paces, set distances, race projection pace, best-effort pace, weather band labels, the digest's weight line, the plan preview line, the assistant's keys (`weekly_km_*`, `km_min`) renamed per measure with rates (`load_per_km`, `watts_per_kg`) and percentages left alone, body and gym weight, wind and rain on the page, split length follows the distance unit only | done (2026-12-13) | T175a |
| T175c | **No confusion with incoming data.** Every ingest path audited for the unit each field arrives in; one named helper per conversion (`units.garmin_export_*`, `garmin_weight_kg`, `google_health_weight_kg`); `docs/units.md` lists source, field, arrives as, stored as; one real-shaped sample per source asserted in `tests/test_units_incoming.py` (including a real FIT binary and Open-Meteo bodies). Open-Meteo is asked for Celsius, km/h and mm by name and an answer whose `hourly_units` differ is refused, not converted. The Garmin export's speed (read as mm/s) is cross-checked against distance / time and distrusted when it is out by more than 2x. Findings: `floorsAscendedInMeters` was a fallback for the floor count and is removed (no stored row affected); the export speed unit is unverified; details descriptors' `factor` is ignored on purpose | done (2026-12-13) | T175a |
| T175d | **Docs and check.** `docs/honest-limits.md`, README/features/configuration/architecture, CHANGELOG, FUTURE §16 updated; `docs/units.md` is new. Each unit flipped and each page walked in the browser against real data (see the PR) | done (2026-12-13) | T175b, T175c |

### Phase 32 — Year recap · Checkpoint AF: `ready for review`

Asked for by the owner on 2026-12-24, to post a year of activities.

| ID | Task | Status | Depends on |
|---|---|---|---|
| T180 | **Year recap video.** `GET /api/recap` (a year's activities and simplified route shapes, private and excluded ones left out) and a `/recap` page reached from Activities: a 15 s canvas animation in four styles (Months, Glyph, Stack, Warp), Story 9:16 or Feed 3:4, dark or light, with the year's highlights, downloaded as an MP4 encoded in the browser. Barlow Condensed for its type. No map, no place names. A test export found that asking for a hardware encoder made browsers without one refuse; the recap no longer asks | done (2026-12-24) | — |
| T181 | **The recap for anyone: `/wrapped`.** A public page outside the app: Strava or Garmin export ZIPs, FIT, GPX and TCX read in the browser (own readers, no new dependency), nothing uploaded; linked from the demo's banner | done (2026-12-24) | T180 |
| T182 | **Connect with Strava on `/wrapped`.** Off until `STRAVA_CLIENT_ID` and `STRAVA_CLIENT_SECRET` are set; the server swaps the code and revokes, the browser reads the activities. Not tried against Strava yet; Strava's own button artwork to add before launch. Garmin's official API is left out: its programme is for approved businesses and the entry tier sends no past activities | done (2026-12-24) | T181 |
| T183 | **`/wrapped` with something to look at.** A hero with a playing sample, numbered steps, style thumbnails drawn by the real renderer that follow size and theme, an invented sample year, sporty type, and movement that stops for those who ask for less | done (2026-12-24) | T182 |
| T184 | **Say plainly what `/wrapped` keeps, and show how each style moves.** "In your browser" wording, a one-line note that opens into the details, visit log included; looping style thumbnails, drawn only on screen; the player step appears once there are activities, reached by "Make my video", with the count read shown | done (2026-12-24) | T183 |
| T186 | **`/wrapped` on a phone, from Instagram.** In-app browser notice, video first, export links, Share button, link preview added by the server, no file type filter, units no longer remount the page. Not tried on a real phone | done (2026-12-24) | T184 |
| T187 | **"Night sprint" for `/wrapped` and its video.** The landing page's teal-black, contour lines, volt and pink; run, ride and walk checked apart under simulated colour blindness in both video themes; a touch of Malayalam from a bundled font | done (2026-12-24) | T186 |
| T188 | **Recap opens on last year until 31 January.** The public page, the app's page and the Strava year picker | done (2026-12-24) | T187 |
| T190 | **Name and address on every frame of the recap video.** Logo and name left, odeda.run/wrapped right, under a thin line at the foot, clear of a story's bottom 14%; totals moved up; Warp clipped away from the words | done (2026-12-24) | T188 |
| T191 | **Links from `/wrapped`.** Logo to the front page, footer (Demo, GitHub, Privacy), "Try the demo" under the finished video; demo links only on the public demo | done (2026-12-24) | T190 |
| T192 | **Pick the sports for the recap.** Runs, rides and walks in any mix, on `/wrapped` and the app's `/recap`; kinds the year lacks are greyed out and the last one cannot be dropped; the count's word ("RUNS"), the highlights (longest of up to two picked kinds, biggest month, active days), the per-kind row and the file name follow the pick | done (2026-12-25), not deployed | T191 |
| T193 | **Timeline style, with place names.** The year one activity at a time at its real place: date and a running total up top with activities, hours and cities; the route of the moment bright with a dot on the faint ones before it; the camera glides near, cuts to somewhere new; the city or "Indoors" and its distance below; races hold the screen with their name, distance, time and "race 2 of 3"; it closes on the city where most was done. 15 s for a quiet year, up to about 36 s for a busy one. Cities from a bundled GeoNames list (CC BY 4.0, 32k cities of 15,000+, 394 KB gzipped, `scripts/recap-places.py`) fetched only when the style is picked and looked up in the browser. Names and race flags come from Strava (API and export CSV) and from `/api/recap` (`name`, `race`), otherwise from words like "marathon" in the name. Not exported on this machine The camera holds the area at a steady closeness, so earlier routes stay in sight and build up; it zooms out at once for a long ride and cuts when the next route is out of the picture; each activity gets 0.3 s where the year allows (ordinary ones at most 24 s), checked on 460 frames of a real year. | done (2026-12-25), not deployed | T192 |
| T194 | **Dial style.** The year place by place: starts within 60 km are one place, named by its usual city and country, in a round map that grows with its routes, the latest bright; a ring of months with a tick for every day done, the day of the moment in pink; the place and its route count up top; the year's distance, a table by sport and activities, moving time and climb below; between places a globe turns (Natural Earth 1:110m land, public domain, 18 KB gzipped, `scripts/recap-land.py`) with the way drawn as an arc; it closes on the longest race, or else the longest activity, counting up its distance, time and climb. Real maps are on by default (the owner's call, 2026-12-25) and a "Real maps under the dial" switch turns them off: one wide Mapbox static image per place and up to 8 sharper ones for its closer views (800 px at 2x, about one image pixel per video pixel), each centred on the area rounded to about a kilometre, all fetched and decoded before the preview plays or the video is made, and only for the Dial; on odeda.run through the server's proxy, so Mapbox does not see the IP, and the edge logs none of them (no visit or error log for `/mapbox/`, the owner's call, 2026-12-25), and the wording says so; without them, contour lines and rings. Not exported on this machine | done (2026-12-25), not deployed | T193 |
| T195 | **Pick the video's length.** Auto, 15, 30, 45 or 60 s (30 and "customize it" are the owner's ask of 2026-12-26, the other steps a suggestion) for all six styles, on `/wrapped` and `/recap`; preview, replay and MP4 share it and the file name says it. Auto is unchanged: 15 s for the line styles, what the year needs for Timeline and Dial. A chosen length is planned anew (`pacing.ts`), not sped up: the close, races and globe turns keep a readable time, and in a busy year only the longest races and moves get one, the rest passing as ordinary activities or cuts. A length that cannot work is greyed out with the reason written below (Timeline and Dial when each activity would have under 0.05 s, about 230 activities in 15 s and 500 in 30 s; any style when each would last over 5.5 s, so 60 s wants about 10 activities), and one already picked falls back to Auto and says so. The Dial's maps are not fetched again for another length. Not exported on this machine | done (2026-12-26), not deployed | T194 |

### Phase 33 — A front page for odeda.run · Checkpoint AG: `ready for review`

Asked for by the owner on 2026-12-24, with the style they picked ("Night sprint").

| ID | Task | Status | Depends on |
|---|---|---|---|
| T185 | **Landing page.** `frontend/welcome.html`, a page of its own with next to no script: the night-sprint style (teal-black map contours, volt lime, pink speed stripes, Barlow Condensed, a large ഓടെടാ! in Anek Malayalam, both bundled), phones first, movement that stops for reduced motion. The demo click is the page's aim: one large "Try the demo" with "No sign-up. Nothing to install.", the app's screens taking turns in the hero, the button docked at the foot once the hero is scrolled past and again at the end; installing is the quieter link. A secondary promo for `/wrapped`, with a drawn, looping sample of made-up loops, sits in the hero until 31 January 2027, then removes itself. Screens are single-card crops that fit a laptop window, over faint contours. Large text, 10% larger again from 1800 px wide, the Malayalam in the wordmark leaning like "Odeda", and no watch brand in the pitch lines (owner, 2026-12-24). Hero, the value line, Today, the plan judged, routes, body and gear, ask your data, the year recap, self-hosting and install commands, with screenshots of the synthetic demo only. A logo (lime route loop, pink dot; `frontend/public/`) in the page's header and footer, and as the favicon, phone icon and link-preview image, the favicon and phone icon on the app too. The server gives it at `/` on a demo and at `/welcome` on any instance | done (2026-12-24), not deployed | — |

### Phase 34 — Night sprint in the app · Checkpoint AH: `ready for review`

Asked for by the owner on 2026-12-24: the signed-in app in the colours of the landing page and `/wrapped`, light and dark.

| ID | Task | Status | Depends on |
|---|---|---|---|
| T189 | **Night sprint for the app.** Both themes in `design/tokens.ts` (teal-black, contour lines, volt and pink; dark olive wherever volt would be text on light), condensed italic headings, the loop mark and name in the header, the favicons, run/ride/walk/swim colours checked apart under simulated colour blindness, a teal-to-volt magnitude ramp, README screenshots from demo data. The nav takes its own row on a phone. The pace/HR route ramp and the status colours are unchanged | done (2026-12-24) | — |

### Open decisions

| ID | Question | Status |
|---|---|---|
| D23 | Does Trends fold into Train and Body, or stay its own page? | answered 2026-11-16: it folds into Train as a tab; there is no Body page (D34) |
| D24 | Is there a Doha half-marathon course GPX to build the pacing plan from? | answered: no official file; one was traced from the published course map (approximate, 30 to 80 m, 21.06 km) and is in `courses/`. Use the organiser's own if one is published |
| D25 | Should the page changes reach the old pages at once (T73), or only as each page is redone? | answered 2026-11-17: at once. Race, Compare and Gear were restyled in T73 and every page is in the card style, so nothing is left to decide |
| D30 | Which files can be uploaded as a plan? `.ics` and CSV (`date, title, distance_km`), built in T109. Why those two: whole plans are rarely exported as files by the platforms (TrainingPeaks, Final Surge and Runna have no plan-level ICS or CSV export that was found); coaches mostly deliver through the platform's own calendar, a PDF, or a Google Sheet, and a Sheet downloads as CSV. Higdon's plans are web tables with third-party scripts that make an ICS. PDF is common but not built: it needs reading tables out of a layout. A TrainingPeaks or other iCal feed address can already be subscribed in Settings | decided (recommended, owner not objected) |
| D32 | Edits stay in the app and are not written back to the Google calendar (the feed is read-only, and writing would need a Google login). Recommended: yes | answered 2026-11-17: yes, edits stay in the app for now; writing back to a calendar is a later idea (`FUTURE.md` section 21) |

### Decided

Numbering continues from `docs/history/PLAN-HISTORY.md`, which ends at D16.

| ID | Decision | Date |
|---|---|---|
| D17 | **Light is the default theme.** A browser with nothing stored gets light, not what the OS says. A saved choice, including System, wins. | 2026-11-09 |
| D18 | **The page is capped at 1480 px, and the root font follows the window between 15 and 17 px.** A large display gets margin, not bigger cards. Windows under 52 rem tall use compact spacing so a laptop fits the Today cards without scrolling. | 2026-11-09 |
| D19 | **Explanations open in a popup, not in the card.** `InfoPopover` is the pattern: the answer stays on the page and the working is one click away. Content that is the page (the load charts, the gym detail, a form) still expands in place. | 2026-11-09 |
| D20 | **Today replaces Status.** The route stays `/status`; the nav says Today. Load and gym sit behind a toggle until a Train page exists. | 2026-11-09 |
| D21 | **The race forecast prices the plan's kilometres at the owner's own load per km,** and judges the likely line by the kilometres run over the last 28 days against the plan, not by the plan's session score. A fresh race-morning form is a warning when fitness is falling. The finish range always takes in the Riegel exponent band; the fitness and form adjustments are rules of thumb and are returned apart from the raw range. | 2026-11-09 |
| D22 | **The analytics cache version carries today's date,** so answers about today (the load curve, the race countdown) recompute after midnight and not at the next write. | 2026-11-09 |
| D26 | **Weather comes from Open-Meteo.** Free for personal use, no key, hourly history to 1940 and the same fields as a forecast. Stored per activity so the app never depends on it being up. klimat.app could not be verified. | 2026-11-12 |
| D27 | **A named plan's number is the day's target.** While Higdon's plan is on it beats the club's and the owner's own number, on Mon, Tue and Fri alike. A `GA:` hint, an event stating its own distance, or a race wins. | 2026-11-14 |
| D28 | **Mapbox Standard is the base map,** for its 3D buildings and the flyover. Google photorealistic 3D tiles were tried and removed; the flyover stays on Mapbox Standard. | 2026-11-14 |
| D29 | **Publish as a self-hosted open-source project first.** Not a hosted service: that would hold other people's Garmin tokens and health data on an unofficial login. The official Garmin API is considered after about 500 stars. Detail and steps in `FUTURE.md`. | 2026-11-15 |
| D31 | **A new plan takes over from a day the owner picks** (default next Monday). Earlier weeks keep the old plan's sessions and the judgement they already got; the old source is kept, switched off. | 2026-11-15 |
| D33 | **A ride's totals use the recorded data as is.** A stretch estimated across a recording gap (T86) is drawn dashed and noted, and never counted in distance, heart rate, load or best efforts (T88 dropped). Whether to snap GPS to roads and estimate true numbers is an idea in `FUTURE.md`. | 2026-11-15 |
| D34 | **The nav is Today, Train, Activities, Map, Health.** Train holds the plan, the race, the load and the trends as tabs (Trends folds in, D23). The page that was to be called Body stays **Health**, and the page that was to be called Places stays **Map**. Fewer renames, and each name says what is on the page. | 2026-11-16 |
| D35 | **The default branch is `main`, not `master`.** Renamed 2026-11-16 here, on origin and as GitHub's default, to match the owner's other projects. Older entries in this file and in `docs/history/PLAN-HISTORY.md` keep saying `master` where they describe the past. | 2026-11-16 |
| D36 | **The dev preview is one port, switched on request; dev data is a fresh copy of prod.** `:5173` always shows the working copy of ONE chosen session (`scripts/dev-preview.sh`), never two previews and no extra ports: the box has 4 CPUs and 7.6 GB. Every switch takes a new copy of prod's database so dev and prod do not drift; a data task transforms the copy (migrations run at startup, backfills by hand), never prod, and `--keep-data` keeps it. Prod is changed only by the owner's separate deploy. Sessions do not start their own dev servers. | 2026-12-13 |
| D37 | **Default gear stays wired in.** The incremental sync puts the default gear on an activity it sees for the first time (never on history, never again on one the owner took it off). It had been saved by the Default gear card and used by nothing. | 2026-12-13 |
| D38 | **The claim is "reads and judges your plan, and makes labelled suggestions; not a coach, does not write your plan".** The old line ("does not write plans or coach") was contradicted by the catch-up path, the recovery block and the readiness lines, so the claim was reworded and the features kept. README, ROADMAP, `docs/launch.md`, `docs/importing-plans.md` and `docs/honest-limits.md` use the one wording. | 2026-12-13 |
| D39 | **A rider's share of a ride counted toward a missed long run (`GA_RIDE_TO_RUN`) is one setting.** The race forecast page, the pacing plan and Ask's `race_outlook` all read it (default 0.6); a test sets it and checks the three agree. | 2026-12-13 |
| D40 | **T159 (Garmin zone settings) is to be built,** as its own task after the open work; not in the T171 cleanup. | 2026-12-13 |
| D41 | **The imperial gaps get their own task, T175:** per-measure unit settings (distance, pace, speed, wind speed, temperature, elevation, weight), the server-worded paces and the assistant's keys fixed, conversions verified. Another session is starting it; `docs/honest-limits.md` keeps listing the gaps until it lands. | 2026-12-13 |
| D42 | **`GA_RAW_DIR` and `raw_archive/` are retired, as their own change (T176), not in T171.** Nothing writes the folder (raw payloads live in `raw_documents`) and it is empty on prod and dev (checked read-only 2026-12-13). | 2026-12-13 |
| D43 | **The race's place and time zone come from the goal race, not from the code** (T177). Today `RACE_TIMEZONE` (Asia/Qatar), the race latitude and longitude and `import-fit --tz-offset 3.0` are Doha's, for every install. They are to be read from the goal race's calendar event where it states a place, with a Settings field to set the race location when the calendar does not say; no change for the Doha race. | 2026-12-13 |
| D44 | **`renormalize` (with `derive`) is to rebuild everything derived from the stored raw responses** (T178): streams, laps, zones, run/walk, Garmin scores and body rows, not only the daily series and the activities. Until then the docs say exactly what it rebuilds. | 2026-12-13 |
| D45 | **`scripts/verify_docker.sh` is deleted.** It destroyed and rebuilt the volume `garmin-analytics-data`, the production volume's name, and nothing but a history document referred to it. Removed in T171. | 2026-12-13 |
| D46 | **The small leftovers are cleared in T171** (owner, 2026-12-13): two unused screenshots, `frontend/scripts/verify-zoom.mjs`, the unused `@deck.gl/react` dependency, the `test_review_*` files renamed for what they test, `tools.call` catching every exception, the database and token paths no longer shown to a caller who is not signed in, and a security-contact issue template. The stale worktrees and branches were removed by the owner the same day. | 2026-12-13 |
| D47 | **Bike maintenance design** (T179). The odometer of a service item is the gear's total distance (initial + tracked rides), so a service logged for a past date records the odometer on that date. An item is due by whichever of its km or day interval comes first; "due soon" is within 15 % of the interval (km) or 14 days left (min of the two thresholds' share), "overdue" at or past it. A new item with no last-done starts counting from the day and odometer it was created (nothing is guessed). Chain wear is a logged reading in % (0.5 warns, 0.75 is replace, the Shimano 11/12-speed gauge values); a reading beyond a limit makes the chain overdue whatever its km. Logging a service never edits rides; deleting a log entry re-derives the item's last-done from what remains. Templates are suggestions the owner applies; nothing is created on a bike without a click (or a request). Shorter intervals than the usual textbook ones for Doha dust. | 2026-12-21 |
| D48 | **The landing page is the front page of odeda.run, the app one click behind "Try the demo".** A self-hosted install still opens straight into the app (the page is at `/welcome` there). Links into the demo and `/wrapped` are unchanged. Recolouring `/wrapped` and the recap video from orange to the new accent is not part of it. | 2026-12-24 |

### Parked (not planned; ask the owner before starting)

- **`indoor_cardio` and `hiit` become `other`** in `activities` (`ingest/normalize.py`
  `TYPE_MAP`). The original type survives only in the raw payload.
- **A brute-force lockout on `APP_PASSWORD`**: login is off by the owner's choice (D2).
- Per-set gym detail, Strava and other sources, and course, heat and non-running load in the race
  forecast: see `FUTURE.md`, which holds the detail.
