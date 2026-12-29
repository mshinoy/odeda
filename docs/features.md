# What it does, in detail

Everything below is computed by the backend and served by the API. The short version is in the [README](../README.md#what-you-get).

## Routes and maps

This is the part that does not exist elsewhere. Garmin shows you 163 unrelated
activities; what you actually have is **one route you have run 163 times**.

* **Clustering.** Tracks are resampled to a fixed number of points *by distance*, so
  a slow run and a fast run of the same loop line up. Two tracks are compared by
  symmetric path overlap — the fraction of each lying within 45 m of the other,
  taking the worse of the two, which is what stops a 5 km out-and-back being
  swallowed by the 10 km route that contains it.
* **Clustering gets some wrong, so you can fix it.** Rename, merge, split, or move a
  single activity. A route you have touched is *pinned* and never re-filed
  automatically.
* **Segment analysis** — the headline. Each attempt is split into fixed segments
  (200 m / 500 m / 1 km depending on route length), and each segment's speed is
  divided by *that attempt's own average* before aggregating. So the profile shows
  where **the route** is fast or slow rather than which days were, with median HR,
  gradient and cadence alongside.
* **Map data.** Per-activity tracks, a two-attempt comparison, a lifetime heatmap
  aggregated server-side onto a grid, and per-activity streams (`/streams`) as one
  column per channel with one entry per sample — lat/lon are null where there was no
  GPS, so a map and a chart index the same arrays.
* **Indoor activities degrade gracefully.** A treadmill run has no route and no
  track, and everything else still works.

## Year recap

**Year recap** on the Activities page plays a year's runs, rides and walks as a 15-second
animation with running totals. Pick a style (Months, Glyph, Stack or Warp), a size (Story 9:16
or Feed 3:4) and dark or light, then **Download video** for an MP4. The browser makes the video
and uploads nothing. It draws route shapes only, without a map or place names, and leaves out
activities marked private or excluded from statistics. A shape can still be recognised by
someone who knows the area.

**For someone else's files**, `/wrapped` is the same recap without the app: it reads a Strava or
Garmin export ZIP, or FIT, GPX and TCX files, in the browser. Connect with Strava appears when
`STRAVA_CLIENT_ID` and `STRAVA_CLIENT_SECRET` are set.

## Your edits survive every sync

Garmin gets things wrong. The design point:

```
activities   ← what Garmin said.   A sync rewrites this freely.
overrides    ← what you said.      Nothing in the sync path touches it.
v_activities ← COALESCE(override, garmin_value).  Everything reads this.
```

A sync *cannot* clobber an edit, because there is no code path where it would even
look at the overrides table. Every edit is timestamped and revertible to the value
Garmin supplied. Editable: title, activity type, notes, RPE, private, whether it
counts as a race, and exclude-from-stats — for the time you left the watch running in the car.

Excluding an activity removes it from *every* statistic, not just the obvious ones:
the training-load curve, the records wall, the lifetime totals, the streaks, the
weekly running volume and your shoes' mileage. Retyping a walk as a run moves it
between the per-sport totals everywhere for the same reason — everything reads the
same edit-resolved view.

Adding another editable field is an entry in [a registry](../odeda/db/fields.py)
plus the matching attribute on the API's response model; the view DDL, validation and
the `/api/fields` description an editor is built from are generated from the registry.
See [CONTRIBUTING.md](../CONTRIBUTING.md#adding-an-editable-field).

## Gear

Shoes, bikes, straps — brand, model, nickname, purchase date, an initial distance
offset for mileage they already had, and a retirement threshold with a warning state.

* Assign gear to **any** activity, retroactively, at any time.
* **Bulk reassign** across a date range and activity type — the only sane way to add
  gear to years of imported history that has none. A dry run tells you how many
  activities it would touch before you commit. By default it replaces an earlier
  assignment of the same kind; `only_unassigned` makes it additive.
* Default gear per activity type, applied to **new** activities only (the ones an incremental
  sync sees for the first time; never to history, and never again to one you took the gear
  off) — backfilling four years of history with today's shoes would simply be a lie.
* Mileage counts activities you have not excluded from stats, so a bad GPS fix does
  not retire your shoes early.

### Bike maintenance

Each gear item (bikes first) can carry **service items**: chain, cassette, chainrings, tyres,
brake pads, cables, wheels, a lube, a full drivetrain clean. An item has an interval in
distance, in days, or both, and is due by whichever comes first. Progress runs on the bike's
**odometer** (the mileage it had before tracking plus the rides on it), so every ride moves
every bar.

* **Status:** OK, **Due soon** (within 15 % of the distance interval, or 14 days) and
  **Overdue**. The Gear page lists each bike's items worst first with the distance and days
  left; a card shows a count; **Today** shows a "Maintenance due" card only while something is
  due; and Ask's `gear_status` and `service_status` say what is due.
* **Done** restarts an item's count from the bike's odometer on the date you give, so
  "I changed the chain last Tuesday" works; cost and a note are optional. The **log** keeps
  every service with the odometer at the time, and Remove undoes one.
* **Chain wear** is a logged reading in % (a chain checker). 0.5 % warns and 0.75 % means
  replace by default, whatever the chain's kilometres; a reading older than the last
  replacement is ignored, and logging one ticks off the "Chain wear check" reminder.
* **Standard items:** *Add standard road-bike items* creates a set for a bike (lube every
  150 km, a drivetrain clean and a chain-wear check every 600 km, chain 2,500 km, tyres 3,500
  km, brake pads 2,500 km, cassette 7,500 km, chainrings 9,000 km, cables yearly, wheels
  every 3,000 km or 6 months). The intervals lean short for a dusty climate; every one is
  editable. Nothing is created until you press it, and counting starts that day.
* A new item with nothing logged counts from the day and odometer it was created; Odeda
  never guesses what was done before. Logging a service never edits a ride.

## Lab results

On the Health page, for blood tests and the like.

* A table of each test: the latest value, the one before, the change, the lab's printed range and
  whether the value is inside it, and a target you set yourself.
* A trend chart per test with the lab's range shaded and your target dashed. ECG readings are
  listed apart and not charted.
* Results come from a CSV (`date, test, value, unit, reference, source`) or a short form. A file
  loads whole or not at all, and loading it again changes nothing. A report (PDF or picture) can be
  kept with its date; nothing is read out of it.
* Numbers and ranges only. Nothing here diagnoses or advises, values are never converted, and they
  appear in no recap, video or digest. They are inside the database, so inside a backup too. The
  public demo shows made-up results.

## Aggregates

Lifetime and per-period, filterable by type, date range and gear: totals, "you have
run 833 times over 3.3 years at an average of 5:42/km", pace / distance / duration
histograms, HR-zone split, day-of-week and time-of-day heatmaps, seasonality,
consistency streaks, a records wall, and year-over-year change on every headline
metric.

Average pace is **distance-weighted** (total distance over total time), not the mean
of per-activity paces — otherwise a 400 m stride counts as much as a 30 km long run.

## Following a plan

Your calendar is your routine: the runs, rides and gym you do when you are not following
anything. When you follow a published plan (Hal Higdon's, say), you set it in the app, and
for as long as it is on, **the plan is the main focus**.

On **Train → Plan**, paste the plan's table: a row per week, the week number and then
Monday to Sunday, with a distance and a unit in each cell (`4.8 km run`, `3 mi run`),
`30 min cross`, `3.2 km run or cross` or `Rest`. Anything after the last week (a copied web
page carries its menu) is ignored. Odeda then:

* **Fits the plan to your week.** The long run goes on the day your calendar puts your
  long run, the other runs on your other run days, a cross session on a ride or swim day.
  You see where every day landed and can change any of them; what it could not place
  neatly is marked "placed by me, check it".
* **Says what it could not read.** A cell it cannot read is listed with the reason and
  left out, never guessed, and a plan with too many of them is refused.
* **Counts weeks back from your race.** The plan's last week is the week of your race
  (your calendar's, or the date you give), and the race lands on its real day.
* **Takes over from the next Monday**, or a day you choose. Earlier weeks keep what they
  were judged against, and nothing is deleted.

While the plan is on, the runs it asks for replace the calendar's runs and rest days in
its weeks, and a calendar ride or swim on a day the plan asks for cross-training is that
cross session. **Everything else is still judged from your calendar**: the gym, and a ride
on another day. A plan's tune-up races are optional, so skipping one is not a miss, and
its goal race is the last one. After the plan's last day, or if you stop it, the calendar is
judged again for every sport. Published plans are other people's work, so none are
bundled: you bring the table. It can also come as a file with a row per session, a dated
export, or typed into a grid, and a session can be a ride by time, a swim in metres or a brick:
see [Bringing a plan in](importing-plans.md).

## Power, form and Garmin's own numbers

A watch that records running power and form (a Fenix 8 does; a Forerunner 245 does not)
gives each run a **Power and form** panel: power (average, normalized, peak), ground
contact, bounce, stride, stamina, Garmin's load and its power zones, with the first half of
the running compared to the second and the energy per kilometre against your usual. The map
and the chart can be coloured by any of them. A run from a watch without them shows none of
this, never zeros.

Garmin's run and walk detection gives a run without a recorded workout a **Run and walk**
panel; at slow running paces it can cut one run into short stretches, so it says so, and a
recorded workout's own laps always win. The **Garmin** tab under Train sets Garmin's race
predictions, readiness, load balance and other scores beside your actual efforts and
Odeda's own numbers without calling either right, and Today shows how long Garmin asks you
to sleep tonight. Every activity remembers its watch, the health trend charts mark the day
a new one took over, and the assistant says so when an answer spans the change.

## And the rest

**Units.** Metric or imperial in one click, then any measure on its own, in Settings: distance
(km, mi), pace (min/km, min/mi), speed and wind (km/h, mph, m/s, knots), temperature (°C, °F), climb
(m, ft), rain (mm, in) and weight (kg, lb, st). Every page, chart axis, tooltip, the mile splits, the
assistant, the weekly digest and the race review follow each choice. What is stored never changes.
[What each source sends, and how it is converted](units.md).

Training load (TRIMP → CTL/ATL/TSB with ramp-rate warnings), recovery trends against
rolling baselines (RHR, HRV, sleep, Body Battery) with anomaly flags, rolling best
efforts, aerobic decoupling, efficiency factor, VO2max, and a race panel with a
Riegel projection.

Best efforts are extracted from every activity that has a distance stream, but the
records wall and the race projection only read the foot-borne ones. A bike covers
5 km in nine minutes; letting that count as a "5 k PB" makes the wall meaningless
and the Riegel projection — a running formula — absurd. Ask the aggregates for
cycling and you get the cycling records, which is the case where you meant it.
