# Changelog

Versions follow `MAJOR.MINOR.PATCH`. While the app is below 1.0, a new **minor** version
is a release with new things in it, and a **patch** is a fix. The version lives in three
places, kept equal: `pyproject.toml`, `odeda/__init__.py` (what Settings, then
About, shows) and `frontend/package.json`. A release is a commit on `main` with that
version, tagged `vMAJOR.MINOR.PATCH`.

## Unreleased

- **A unit for every measure, and every conversion checked:** Settings > Basics keeps the Metric / Imperial one-click preset and adds a choice for each measure: distance (km or miles), pace (min/km or min/mile), speed and wind (km/h, mph, m/s, knots), temperature (°C or °F), climb (m or ft), rain (mm or in) and weight (kg, lb or stone). Weight, wind and rain now follow the choice everywhere (health cards and charts, gym lifts, the weather chip and race card, the digest, Ask), and the interval, lap, best-effort and race-projection paces that the server words now say min/mile when you chose it. One table of exact factors is shared by the server and the page, and a test on each side fails if they drift; every conversion has hand-worked cases, round trips and rollover rules (7:59.6 per mile reads 8:00). An install that was Imperial stays Imperial, now with pounds. What each data source sends (Garmin, FIT, the Garmin export, Google Health and Fitbit weight, Open-Meteo weather, calendars and plans) and how it is converted is written in `docs/units.md`; Open-Meteo is asked for Celsius, km/h and mm by name and an answer in another unit is refused rather than converted. A floor count is never read from a metres field.
- **Dev preview, one port for whichever session you want to see:** `scripts/dev-preview.sh <worktree, branch or session>` puts that session's working copy on `:5173` (UI and API both), with a fresh copy of the real data each time, the branch named in a corner note and on the sessions board. Developer tooling only; the app itself is unchanged.
- **A half-done day is green, not red:** in the "This week" list a day turns red only when every session that counts was missed. Run done and gym missed is green, with just the "Missed" words in red; done plus short is amber. A skipped optional session stays neutral.
- **Scroll the weekly-km chart on Today:** arrows (or the left and right arrow keys) move the chart's nine weeks earlier or later, four at a time, back to the first week with data and on to the week after the race; a "This week" button returns. The scale fits the weeks in view and the current week is outlined.
- **Default gear now applies (a behaviour change, decided with the owner on 2026-12-13):** the Default gear card saved its rules but a sync never used them. The incremental sync now puts the default shoes (or bike, or strap) on an activity it sees for the first time, never on history and never again on one you took the gear off.
- **Less shown before sign-in:** `/api/health` no longer reports the database path and `/api/auth/status` shows the Garmin token folder only once you are signed in. A tool of the assistant that fails unexpectedly now comes back as an error result, not a crashed chat turn. Security reports have an issue form that asks only for a contact. Test files named for a past review are renamed for what they test; two unused screenshots, a zoom script and the unused `@deck.gl/react` dependency are gone.
- **Removed `scripts/verify_docker.sh`:** it deleted the Docker volume `garmin-analytics-data`, which is the production volume's name, and nothing referred to it.
- **One `GA_RIDE_TO_RUN`:** the pacing plan and Ask's race outlook now use the configured value too, not a fixed 0.6, so they agree with the Race page when it is set.
- **Cleanup and up-to-date docs:** `odeda doctor` no longer reads the Google Health token file as a Garmin sign-in; the catch-up and road-to-race lines say miles on an imperial install; Today and Settings read the Garmin status in one shape. Dead code is removed (unused unit helpers, old synthetic-route shapes, three frontend modules only their tests used). The README, configuration, connecting, architecture, features, honest-limits and Google Health docs, `ROADMAP.md`, `FUTURE.md` and `PLAN.md` now describe what is built, including the five Train tabs, Ask, every environment variable and every command.
- **A catch-up path to race day:** the Plan tab has a new card, labelled a suggestion, that says what to run each week left before the race, starting from what you really run (not from the plan). Weekly kilometres rise 10% a week from the higher of your 28-day average and your last 7 days, so the path never asks for less than you just ran (and never goes past the plan's own week); the long run builds 15% a week from your longest recent run and never goes past the plan's own; race week and any easier week are the plan's. It moves the plan's own runs and adds none, names the long run as the one not to skip and the "or cross" days as the first to drop, warns (and never blocks) when the last 7 days jumped more than 15%, and says plainly, with the figure, when the ramp cannot reach the plan's weekly totals before race day. It is recalculated on every visit, so running more lifts the later weeks. Ask can read the same numbers (`catchup_path`). It is not coaching or medical advice.
- **Miles as well as kilometres:** Settings > Basics has a Units choice, metric or imperial. Imperial shows miles, min/mile, mph, feet and °F everywhere: distances, pace, speed, climb, weather, chart axes and tooltips, the splits (a mile each) and the race pacing table (a mile each). Nothing stored changes (metres, seconds, Celsius), so you can switch back and forth. The assistant, the weekly digest and the race review say miles too, and a training calendar written in miles ("7 mi", "7 miles") is read. Metric stays the default; on the read-only demo the choice is kept in your browser.

- **Race-morning weather and what it costs:** Train > Race (and a line on the Today race card) shows the weather for the start hours: typical for the date from 15 years of Doha mornings until the forecast reaches the race (15 days out), then the real forecast. Beside the finish range it says what your own heat curve adds ("about 35 s on top"), or "no heat cost expected", or why there is no cost when the curve lacks data. The finish range itself is unchanged. The assistant can answer it too (`race_weather`).
- **A tidier filter bar on Activities, 100 per page:** search, type, dates and a Filters menu (Races, Edited) sit in one row; what is switched on shows as chips you can remove, with Clear all. The list now pages 100 at a time, up from 50.
- **Fixed: "All time" on Activities showed only the last 30 days.** The chip was wired to the page's 30-day default, so choosing it changed nothing and the list stopped at about a month (11 activities) while 514 were stored. It now removes the date limit.
- **Ready to share:** the README now offers Garmin's data export as a way in with no sign-in, and the repository has a `SECURITY.md`, a pull request template and drafts of launch posts in `docs/launch.md` (not posted).
- **Fixed: two tests depended on the date they ran.** The forecast taper test and the seeded load-curve test read today's real form while their data ended on a fixed day, so they failed as days passed. Both now use the fixed day.
- **Upload your Garmin export in the app:** Settings has a new "Import your Garmin export" card. Ask Garmin for your data export, then upload the ZIP as it arrives: no Garmin sign-in, a progress count while it reads, a plain summary after, and loading the same export twice is safe. The old `odeda import-zip` still works.
- **Know who visits the demo:** the demo's edge writes a private visit log (real visitor address, country, path, referrer) and `scripts/demo-stats.py` summarises it on the machine: visitors, page loads and explorers per day, countries, referrers, what people opened. Bots, scanners and map requests are left out; no cookies, nothing sent to anyone.
- **The public demo stays current:** `scripts/demo-refresh.sh` reseeds the demo so its newest activity is today and its plan is always mid-build, swapping it in with a few seconds of downtime; run it from cron every other day. The demo plan's dates now roll with today instead of being fixed.
- **Done optional sessions show green:** on the week list, an optional session you completed (a 5 km race, an easy spin) is now marked green like the others; skipped optional sessions stay neutral.
- **Along the run, clearer on every tab:** heart rate is red, heart rate is shown as the watch recorded it (every 2 seconds on the Fenix), power and form are lightly smoothed (10 seconds), and pace stays smoothed at three minutes, and the selected tab is a white pill you can see. The buttons no longer jump when you switch tabs (the note under the title has its own line).
- **Run and walk, laid out like Garmin Connect's:** the panel now shows the run time and walk time as two totals and a step chart over the session (a run is the lower step, a walk the higher one), in the app's run orange and a light blue, instead of a black and grey strip.
- **Fixed: the sync status failed during the laps step.** The status page returned an error while a Sync was fetching laps and zones, because its response type only knew the details step. It now accepts both, and a test covers it.
- **Ask answers are formatted and in a bubble:** the assistant's headings, bullet and numbered lists and **bold** now show as such instead of raw asterisks and dashes, and each answer sits in its own bubble opposite yours. The text is read into plain elements, never HTML.
- **Which watch recorded what:** every activity remembers its watch. The health trend charts mark the day the Fenix 8 took over (the readings on either side are two instruments), an activity page names its watch once there is more than one in the history, and the assistant says so when a trend or comparison crosses the change.
- **Sleep need and what drained Body Battery:** Today shows how long Garmin asks you to sleep tonight and the bedtime it suggests, and the Garmin tab sets that against last night's sleep and lists what Garmin says moved Body Battery (a run's cost, for one). Garmin is still learning the ideal bedtime window on a new watch, and the page says so.
- **Garmin's own numbers beside ours:** a new **Garmin** tab under Train. Garmin's race predictions (with a year of history) against your actual best efforts and Odeda's projection, Garmin's training readiness and the factors behind it next to Odeda's score, its load balance against its target ranges, and its endurance score, running threshold power, heart rate at threshold, heat acclimation, fitness age and running impact. It states both sides and how far apart they are without calling either right. The Sync button has a new Scores step, the automatic sync refreshes them, and the assistant can read them (`garmin_scores`).
- **Run and walk, as Garmin sees it:** every run now keeps Garmin's run, walk and stand stretches (fetched for old runs too), and a run without a recorded workout gets a **Run and walk** panel: the pattern it did, a strip of the stretches, how even they were and whether the run stretches shortened. The assistant gets `run_walk` (with an intended pattern, it says how many stretches held it) and `run_walk_history`. Garmin's detection is rough at slow running paces, so the page says so and a recorded workout's own laps always win.
- **What the new numbers say about a run:** the Power and form panel now compares the first half of the running with the second (ground contact, bounce, stride and power, steady inside 2 %), and gives the energy per kilometre against your usual once there are three runs with power to compare. Interval reps show their power, and the assistant reads the same, including the power drift across the hard reps of a session and the stamina a run used by month.
- **Power and running form from the Fenix 8:** a run now keeps the watch's power (average, normalized, peak, second by second), ground contact time, vertical oscillation and ratio, stride length, impact load, stamina and grade-adjusted speed, plus Garmin's training load, effect label, power zones and the Body Battery the run cost. The activity page gets a **Power and form** panel and the map and chart can be coloured by power, ground contact, bounce or stride. Runs from a watch that does not record them show none of this, never zeros. The assistant can read it, and the Sync button's last step rebuilds it from what is already archived.
- **Sync now brings the whole run:** the Sync button used to fetch the activity and its stream but not the watch's laps, the workout it followed or its time in heart-rate zones, so runs since 27 Nov had none and the assistant could not judge an interval session. A new laps step does it, the automatic sync also fetches zones, and the finish message says how many activities still lack any. Re-listing activities no longer replaces a zone-based training load with an average-heart-rate one.
- **The assistant can see the detail behind a run:** sixteen more read-only functions. It can read one run in full (splits, pacing, heart-rate zones, weather, what you came into it with), judge each lap against the pace or heart-rate target the watch was given, and, for a run with no workout recorded, find the run and walk stretches in the speed stream (how many, how long, whether they faded). It can also compare a run with your others of the same distance, follow any measure by week, month or year at the same heart rate, and read sleep, HRV, weight, the race, routes and shoes. For a question none of them answers it can run one read-only SQL query; the database refuses anything that writes, and positions and private tables cannot be read.
- **Ask your data, inside Odeda:** a new **Ask** page in the top bar answers questions about your history in plain language, looking the numbers up with read-only functions and listing which it used. Choose the model in Settings → Assistant: Claude, OpenAI, Gemini, OpenRouter, or a model on your own machine (Ollama, LM Studio). The key stays on the server in a private file a backup does not copy; the page says whether your questions leave your machine; it cannot change anything; and the public demo has no assistant. A cause it suggests is a hypothesis, not a diagnosis.
- **Claude can read your data:** `odeda mcp` serves the assistant's read-only functions to an AI app such as Claude Code or Claude Desktop (over MCP, through a pipe the app starts, with no network port), so you can ask about your history in plain language. The database is opened read-only, so nothing it does can write. Connect with `claude mcp add odeda -- docker exec -i odeda odeda mcp`; see `docs/assistant.md`.
- **Assistant, first step:** ten read-only functions an assistant can call over your data (an overview, weekly summary, personal bests, a distance's best effort by year, two periods side by side, heat effect, training load, a body or recovery measure by month, activity search, plan status). Each returns finished numbers with their source and none writes anything. Nothing in the app uses them yet: the Claude tools and the chat come next.
- **More than one plan at once:** a plan for other sports (a strength plan, say) now runs beside the one you follow instead of replacing it; a plan for the same sports still replaces it from the day it takes over. The Plan page lists each plan with its own Stop button, Today names them together, and each is judged on its own sports. A strength session needs no amount.
- **More ways to bring a plan in:** the Plan page has a **Choose a file** button and an **Edit as a table** grid, and reads a file with one row per session (`week,day,session`) or dated rows from a training site, not only a pasted weeks-by-days table. A day can hold several sessions (a swim and a run, a bike then a run), swims are judged in metres and rides by time, and `odeda plan-check` reads a plan file, for one converted from a PDF, and says what it could not read without touching anything. See `docs/importing-plans.md`.
- **Fix:** following a plan now fits it to your week the same way every time. A Monday with both a run and a gym session was read as a run in one run of the app and as the gym in another, so the same plan landed on different days. A weekday with a run is a run day, and a one-off ride no longer turns a day into a ride day.
- **Plan note:** the decisions on bringing your own training plan (the calendar as the baseline, the plan as the main focus, fitting a plan to your week, taking over from next Monday) are written into the future plans. No change to the app.
- **Follow a plan:** paste the table of a plan you follow (Hal Higdon's, for one) on the Plan page and Odeda fits it to your week (your long run stays on Friday, your runs on Monday and Tuesday), shows where every day landed and every cell it could not read, and takes over from the next Monday. While it is on, the plan is the main focus: it replaces the calendar's runs in its weeks, a ride on a cross-training day counts as the cross session, and the gym and your other rides are still judged from your calendar, which comes back after the plan or when you stop it. `or cross`, `30 min cross`, optional tune-up races and the goal race are understood, and a run-or-cross done as a ride no longer counts against your run kilometres. No published plan is bundled: you bring the table.
- **Fewer chips on the Map panel:** the activity types show the four most common as chips and the rest behind a **More** menu, so the three filter rows no longer push the route list far down. A type you have chosen always stays visible. Same on Activities and Trends.
- **Filters are chips:** Map, Activities and Trends pick the type from chips and the dates from presets (All time, 30 days, 90 days, This year, Last year) with a Custom range that opens already holding dates, so there are no empty date pickers and no browser dropdowns on those pages.
- **Re-clustering runs in the background:** asking for it no longer holds a request open for as long as it takes (about 13 s for 500 tracks, more as the history grows). It starts at once and reports progress and the counts when you ask; only one runs at a time, and not while a sync is running.
- **Draw the missing path yourself:** when a ride has a stretch the watch did not record, **Draw the path** under the map lets you click the way you went. Your path replaces the estimate (drawn solid, labelled as yours), **Remove my drawing** brings the estimate back, and neither ever counts in the ride's distance, heart rate, load or best efforts. The same note now also reads "Estimated from another activity" when the source has no name.
- **Heat and your pace:** Trends has a card that says what heat costs you, from your own runs: about how many seconds per kilometre for each °C above 15 (on the first look at the real data, about 2.8, so roughly 48 s/km slower at 32 °C), the median pace and heart rate by temperature band, and whether your heart rate moves or you slow down instead. Each warm run's weather chip gains a weather-adjusted pace, the pace it would have been on a cool day. It controls for run length and the time of year, and says so and holds back when there is not enough data to be sure.
- **Plans brought up to date:** `PLAN.md` says where things stand on 29 Nov and what is left (T82, T87, T94, T69 and T72, and T68's review); `FUTURE.md` opens with a table of where every idea stands; the roadmap marks the demo and the post-race review as in.
- **Roadmap:** weight against calories is parked until a daily food intake can come in (typed or imported), with the reasoning kept in the future plans. The weekly digest and the post-race review are marked as built.
- **The digest folds into the Last week column:** no extra card on Today, so the page keeps its height. Under last week's days it adds what they cannot show: your weight against the week before, and resting heart rate and HRV. `odeda digest` still prints the full set. Session names in its missed line no longer carry a stray space.
- **Fix:** the weekly digest and post-race review changes were merged with a stray conflict marker that stopped the app starting. Removed.
- **A weekly digest:** Today has a Last week card, and `odeda digest` prints the same, a few plain lines on the last finished Monday-to-Sunday week: km run of what the plan asked, sessions done, the long run, anything missed, your weight (a weekly average against the week before, so one wet morning says nothing) and resting heart rate and HRV.
- **A post-race review:** for three weeks after a race, Today shows the result against the finish range the app had before the start (how far from the likely time, and whether inside, faster or slower than the range), then a recovery block: about a day per 3 km raced, the first third with no running, then easy runs sized from your last four weeks. The range is saved each time the forecast is served, so the comparison is against what the app really said, not a forecast that already knows the result.
- **Today says what became of the session:** once today's run or ride has an outcome, the headline reads "Done · 10.2 km" (or "Short · 5.0 km of 9.7 km", "Missed") with the session's name above it, in place of "Today's sessions are done".
- **A quieter Today card:** it no longer repeats "Today" above the headline, since the date line already says it.
- **A backup button:** Settings has a Download backup card, and `odeda backup` does the same from the command line. One zip holds the database (every Garmin response and every edit) and your course files. Your Garmin and Google sign-ins are left out on purpose, so the file is safe to keep in a cloud folder; sign in again after restoring. Restore steps are in the configuration docs.
- **A banner when the data stops updating:** if your Garmin login lapses, every page says so at once and points to Settings. If any other source (Google Health, the training calendar) fails two automatic runs in a row, the banner says that too, with what the source reported. One failed run says nothing, and the banner goes when a run succeeds.
- **Weeks are Monday to Sunday at New Year too:** the weekly totals in Activities and the biggest-week record cut the week of New Year in two (Dec 28 to Jan 3 read as two light weeks). They now use ISO weeks like the plan and Today.
- **The plan driving your numbers is named on screen:** Today and Train show the published plan the week notes name ("Higdon Novice 1 · week 5 of 12"), which takes precedence, or otherwise the calendar's own name. Any plan name works in the week note, not only Higdon's. Each session still to come in the week list shows its distance, and the Today card says what the published plan asks for that day ("Higdon Novice 1 asks for 6.4 km, easy run").
- **Laptop screens look like the browser at 90%:** the interface is a tenth smaller up to 1440 px wide, so a 13-inch screen has room at the sides, and the page padding is fluid (24 to 48 px) instead of a fixed 32 px. Large displays are unchanged.

- **Mapbox on the public demo, without the token on the page:** `VITE_MAPBOX_PROXY` makes the map library
  ask this site for map data and a server in front (`deploy/demo`) adds the token, allows only map
  requests and limits how fast they can be made.
- **Hosting the demo:** `deploy/demo/` has what runs the public demo at odeda.run behind Cloudflare.
- **Demo mode:** `GA_DEMO=1` makes an instance read-only for a public demo. Every change is refused with a
  clear message, there is no sign-in, and a banner says the data is synthetic.

## 0.3.0: Odeda, and a first run that is easier (2026-11-19)

*Odeda* is Malayalam for "run, da!". The name no longer leads with Garmin's trademark.

- **First run:** Settings has a Basics card (time zone, resting and maximum heart rate) and a
  Password card, and Today shows a short first-run checklist. Changing heart rate recomputes
  the stored training load. A password chosen in Settings survives a restart.
- **README and docs:** a short front page with a screenshot gallery, the detail moved to `docs/`,
  a bug-report issue template, and a public `ROADMAP.md`.
- **Demo data:** the seeder now gives strength sessions real exercises, sets and weights, and
  lays its synthetic runs and rides onto recorded Doha routes. `scripts/demo-plan.py` loads a
  matching half-marathon plan.

- **Renamed:** the Python package is `odeda`, the command is `odeda` (it was `garmin-analytics`),
  and the Docker image and containers are `odeda`, `odeda-api-dev` and `odeda-ui-dev`. The UI
  title, the API title and the licence holder say Odeda.
- **Existing installs:** rebuild with `docker compose up -d --build`, then use `odeda` in place of
  `garmin-analytics` in commands (`docker compose exec app odeda doctor`). Nothing else has to change.
- **Kept on purpose:** the data volume is still `garmin-analytics-data` (renaming it would start
  from an empty one), the settings still start with `GA_`, the session cookie is still
  `ga_session`, and the Garmin token folder is still `~/.garminconnect`. Outside Docker, an
  existing `~/.local/share/garmin-analytics` folder is used until a new `odeda` one exists.
- **Older entries** below and `docs/history/` keep the old name; they describe what it was called then.

## 0.2.0: the redesign and the Train page (2026-11-16)

- **A new look everywhere:** every page is in the card style, with the question each card
  answers as its title. Map, Routes, Health, Trends, Race, Compare, Gear and Settings were
  restyled.
- **Train:** Plan, Race, Load and Trends are tabs on one page. The nav is now Today, Train,
  Activities, Map and Health.
- **Plan that steers:** the day's target follows the plan in use, a session can be edited,
  a plan can be uploaded, a ride on a long-run day pays off part of it, and Today says when
  a long run was missed or cut short.
- **Race:** a race-day pacing plan and a taper check on the race card.
- **Activity pages:** answers first for runs, rides and gym, laps and workout steps against
  the plan, weather and wind, routes coloured blue to red.
- **3D flyover:** replay readout, Mapbox Standard base map and a fast MP4 export.
- **Fixes:** no line across a recording gap, no average pace across sports, no change shown
  against a near-empty year, no duplicate keys on Today.
- **Project:** `PLAN.md` is the tracker and a commit hook keeps it current; the default
  branch is `main`.

## 0.1.0: the MVP (2026-11-09)

Everything built up to this point, recorded in [`docs/history/PLAN-HISTORY.md`](docs/history/PLAN-HISTORY.md).

- **Sync:** Garmin Connect, the Google Health scale (or a Fitbit export) and a training
  calendar, every six hours, resumable and raw-first. Your edits survive every sync.
- **Today:** the day's session, readiness and sleep, the race countdown with a finish
  range and race-morning form, this week and last week by day, and the weeks of
  kilometres against the plan.
- **Activities:** cards and a table with maps, heart-rate zones, splits and gym
  sessions; editing; comparing two to five.
- **Routes and the map:** loops clustered by ground covered and timed by the lap, segment
  analysis, a lifetime heatmap.
- **Health and Trends:** sleep, HRV, resting heart rate, Body Battery, weight and body
  composition back to 2014, records, streaks and year over year.
- **Plan:** the calendar read and judged, session by session.
- **Gear:** mileage, retirement and bulk reassign.
- **Analytics fixes in this release:** the load curve runs to today, readiness wording
  follows the number, gym sessions match the plan, and the analytics cache refreshes at
  midnight.

Next: see [`PLAN.md`](PLAN.md).
