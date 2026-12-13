# Launch posts

Drafts for announcing Odeda. Nothing here has been posted. Each one leads with the demo and a
plain statement of the limits, because the first questions are always "is it official?" and
"where does my data go?". Replace the bracketed parts before posting, and answer comments the
same day.

Facts to keep straight: it is self-hosted and single-user; the Garmin login is unofficial; the
Garmin data export works with no login (upload it in Settings); the demo at https://odeda.run is
synthetic and read-only, and its edge keeps a private visit log (address, country, page), which the
installed app never does; the code is MIT at https://github.com/mshinoy/odeda.

---

## Show HN

**Title:** Show HN: Odeda – self-hosted Garmin analytics that judges your training plan

**Body:**

I run with a club plan and kept finding that Garmin tells me what happened but not whether I am
on track for my race. Odeda reads the plan you already have (your club's calendar, a pasted
table, a CSV), judges every session against it, and says where you stand: on plan, behind, and
what the finish looks like. Odeda reads and judges your plan. It also makes labelled suggestions from your own data (a catch-up path, a recovery block, readiness), but it is not a coach and does not write your plan.

It also finds the loops you repeat and times them, shows a speed profile along each, and keeps
your edits across syncs. One install is one person's data: no accounts, no shared database, and
nobody else's Garmin password anywhere.

Live demo with three years of synthetic training, nothing to install: https://odeda.run

Code (MIT, Docker): https://github.com/mshinoy/odeda

Honest limits: the Garmin sign-in is unofficial and can break. You can skip it entirely by
uploading Garmin's own data export. It is young: about two and a half months old, on one real account.

I would most like to hear whether the plan-judging idea is useful to you, and what your export
looks like if it does not import.

---

## r/selfhosted

**Title:** Odeda: self-hosted training analytics for Garmin (Docker, SQLite, no cloud)

Runs as one container over SQLite, binds to localhost, and the app has no telemetry: your data stays on the
box (the optional AI assistant is off unless you add a key; the public demo's web server does keep
a private visit log, the app you install does not). It syncs from Garmin Connect, or you
can upload Garmin's own data export and never sign in. Demo: https://odeda.run. Code:
https://github.com/mshinoy/odeda. Looking for people to try the install and tell me where it
breaks, especially on ARM and on very large histories, which I have not tested.

---

## r/Garmin and r/running

**Title:** I built a free, self-hosted tool that checks your Garmin runs against your training plan

Garmin shows what you did. This shows whether you are on track for your race: it reads your plan
(Higdon-style tables, your club's calendar or a CSV), marks each session done, missed or swapped,
and gives a finish range and pacing plan. Demo with synthetic data: https://odeda.run. It is free
and open source, and runs on your own computer. You can load your history from Garmin's data
export without giving it your password. Feedback welcome, especially on plans I have not tried.

---

## Before posting

- Check the demo is up and its newest run is recent (it refreshes every other day).
- Watch the visit log with `python3 scripts/demo-stats.py --days 1` and expect a spike.
- Have the first-run steps open and try them once on a clean machine; that is still untimed.
- Reply to every comment in the first day. Do not argue about the unofficial login; agree it is a
  risk and point to the export.
