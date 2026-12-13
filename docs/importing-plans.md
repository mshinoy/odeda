# Bringing a plan in

Odeda reads and judges your plan. It also makes labelled suggestions from your own data (a
catch-up path, a recovery block, readiness), but it is not a coach and does not write your
plan. You bring the plan, in any of these shapes, on **Train → Plan → Follow a plan**. Every one ends in the same
preview, which writes nothing, lists every cell it could not read, and shows where each
session would land before you follow it.

## 1. A table, a row per week

Weeks down the side, Monday to Sunday across, as published plans are laid out. Paste it, or
use **Choose a file…**, or **Edit as a table** to type it in cells (add or remove weeks there).

```
Week  Mon   Tue         Wed                  Thu         Fri   Sat         Sun
1     Rest  4.8 km run  3.2 km run or cross  4.8 km run  Rest  30 min cross  6.4 km run
```

## 2. A row per session

One row for each session, with a header. Several rows on one day are several sessions.

```
week,day,session
1,Tue,Easy run 5 km
1,Thu,Swim 1500 m
1,Thu,Run 30 min
1,Sat,Bike 60 min then run 20 min
12,Sun,Half Marathon
```

* `day` is `Mon` to `Sun`, or `1` to `7` (Monday is 1).
* `session` is written as a cell is: a sport and an amount with its unit. `Bike 60 min then
  run 20 min` (or `+`, or `;`) is two sessions on one day, a brick.
* Instead of `session` you may give `sport`, `amount` and `unit` columns. An amount with no
  unit is not read.

## 3. A dated file

A file with a `date` column (`2026-12-02`, ISO only) and a title is read with its own days, so
nothing is moved to fit your week and the race date does not shift the weeks. Titles, types,
descriptions and measure columns whose name says the unit (`duration_min`, `duration_s`,
`duration_h`, `distance_m`, `distance_km`, `PlannedDuration` in hours,
`PlannedDistanceInMeters`) are read. A bare `duration` or `distance` is not, since the unit
would be a guess.

This is meant for the exports of training sites, but **it has only been tried on made-up files
shaped like them**. If your export does not read, send me the header row and I will teach it.

## What a session can be

| Written as | Judged by |
|---|---|
| `Run 8 km`, `5 mi run`, `7 miles`, `Half Marathon` | distance (a race is its own distance; miles are converted, 1 mile = 1.609344 km, in the calendar as in a pasted table) |
| `Bike 90 min`, `Run 35 min` | time (95% counts as done) |
| `Swim 1500 m` | distance in metres |
| `30 min cross`, `3.2 km run or cross` | any ride, swim or walk, by time |
| `Strength`, `Gym` | the gym, as on the calendar (no amount needed) |

Two sessions of one sport on a day are added into one (the app judges one per sport per day),
and the preview says so. Effort zones, paces and a "main set" are notes: they are not judged.
Load or TSS targets are not read.

## More than one plan

A plan for sports the one you follow does not cover (a strength plan beside a running plan)
runs **beside** it, each judged on its own sports and each stopped on its own. A plan for the
same sports replaces the one you follow from the day it takes over. Runs, rides, swims and
walks compete for the same sessions (a plan's cross-training is any ride, swim or walk), so a
ride plan replaces a running plan that has cross-training in it; the preview says which.

## A plan that is a PDF

Odeda never reads a PDF itself. A PDF plan is **converted first**, then checked, then pasted:

1. Get the text out (`pdftotext -layout plan.pdf plan.txt`) and turn it into the row format
   above, one row per session. An assistant can do this, or you can by hand. Published plans
   glue cells together and carry typos (`2 hs`, `15min`), so read what comes out.
2. Check it without touching the app:

   ```bash
   odeda plan-check plan.csv --race-date 2027-03-14
   ```

   It prints the weeks, the totals for each (run km, minutes of cross-training, swim metres)
   and every row it could not read, and exits non-zero if there are any. Compare the weekly
   totals with the plan's own headline numbers: a mis-read cell shows up as a week that does
   not add up.
3. Paste the file in the app and read the preview.
