# Roadmap

Where Odeda is heading. These are directions, not promises and not dates: the order
follows what people ask for. If something here matters to you, say so in
[Discussions](https://github.com/mshinoy/odeda/discussions) or on the matching issue;
that is how it moves up.

Odeda stays what it is: analytics for athletes who follow a plan, run by one person on
their own machine. It reads your plan and your numbers and tells you where you stand.
It does not write plans or coach.

## Easier to start

- **Garmin's own data export.** Import the ZIP from Garmin's "Export Your Data", so a
  first run needs no Garmin login at all. The import command exists; the aim is to make
  it a first-class way in, from the Settings page.
- **A faster first run.** Less hand-editing of `.env`. A first-run checklist and a
  Settings page for time zone, heart rate and password are already in; a backup button too.
- **A live demo.** *In: odeda.run is a hosted copy with synthetic data, read-only.*

## Smarter about your plan and your races

- **After a race.** *In: the result against the forecast made before the start, then a
  recovery block.*
- **One plan per race.** When you have more than one race in the calendar, each gets its
  own block, forecast and taper, with the history carried over.
- **Moved and swapped runs.** Judge a session fairly when you moved it a few days or
  swapped it with another.
- **Goals.** "A 50-minute 10K": set a target and see what your load, trend and plan say
  about it.
- **Training insights.** A few plain sentences instead of charts to read: load jumped
  this week, the long run is far longer than the last, you are due an easy day.
- **Bring your own plan, any sport.** Higdon's running plans work today. Next: rides, swims
  and triathlon blocks judged by time, zone or load, not only distance; more ways to bring a
  plan in (templates, TrainingPeaks and Intervals.icu exports); a run plan and a ride plan
  tracked side by side.
- **Weather.** Weather is already stored per run and shown on the map as headwind. Next
  comes what it did to your pace.

## Comes to you

- **Ask your data.** A chat inside Odeda that answers questions about your own training
  ("why am I slower, is it effort or weight?") from the same numbers the pages show. It works
  with the model you choose: a hosted one with your own key, or one running on your machine.

- **Summaries.** A weekly note on Today and in `odeda digest` is in. Next: a monthly one, and
  sending it to you instead of waiting for you to open the app.
- **Shareable pages and images.** A clean image or page for a run or a ride, in the
  spirit of the flyover video export.

## Wider reach

- **Miles as well as kilometres**, with min/mile and feet of climb.
- **Gear components.** Chains, tyres and cleats, not only shoes.
- **Other languages.**
- **More sources.** Strava and others, next to Garmin.

## Later, and not promised

- **Edits written back to a calendar.** Today a change you make in Odeda stays in
  Odeda. Writing it back to Google Calendar or another calendar is possible, and not
  planned yet.
- **Weight against calories.** Your weight beside what training burns and what you eat,
  so a stuck scale has an explanation. Odeda has the burn and the weight; it needs a daily
  food total (typed, or imported from a food app) before this is worth building.
- **The official Garmin API**, once there is real demand to justify applying for it.

## Not planned

Several people on one server, followers and feeds, privacy levels, sign-up by email,
password reset by email and single sign-on. All of it serves a service with many users.
Odeda is one person's data in one container with one password, which is why it starts in
a minute. If a household wants two people, they run two containers.
