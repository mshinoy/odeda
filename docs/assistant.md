# Ask your data

Odeda can hand an AI assistant a short list of **read-only** functions over your history, so
you can ask in plain language: how have my 5Ks moved, what changed between last autumn and
this one, how is my load. The assistant calls the functions; **the functions do the
arithmetic**, and every number in an answer comes from one of them.

## Connecting Claude (MCP)

`odeda mcp` serves the functions over a pipe using MCP, the open protocol AI apps use to call
tools. It opens **no network port**: the AI app starts it as a child process.

* **Read-only, enforced by the database.** It opens SQLite with `mode=ro`, so a function that
  tried to write would fail rather than write. Nothing it does can sync, edit or delete.
* **Nothing leaves your machine from Odeda.** What the AI app does with an answer is that
  app's business: a hosted model sees your questions and the numbers the functions return.

With Odeda running in Docker (the container is named `odeda`):

```bash
claude mcp add odeda -- docker exec -i odeda odeda mcp
```

Installed directly, point the app at `odeda mcp` instead. For Claude Desktop, add the same
command to its MCP servers (`"command": "docker", "args": ["exec", "-i", "odeda", "odeda", "mcp"]`).
Other apps that speak MCP can use it the same way; whether a given one can start a local
command is that app's feature, so try it before relying on it.

## The chat inside Odeda

**Ask** in the top bar is a chat page over the same functions, for anyone running Odeda, with no
other AI app needed. Pick the model in **Settings → Assistant**:

| Provider | Needs |
|---|---|
| Anthropic (Claude) | an API key from the Claude Platform |
| OpenAI | an API key from the OpenAI platform |
| Google Gemini | an API key from Google AI Studio (its OpenAI-compatible endpoint) |
| OpenRouter | an OpenRouter key |
| Ollama, LM Studio, llama.cpp, vLLM | nothing: a model on your own machine or network |

A chat-app subscription (ChatGPT, Claude, Gemini) is **not** an API key. The key is billed
separately by the provider.

* **The key stays on the server**, in a private file (`assistant.json` in the token folder,
  readable only by the app), which a backup does not copy. It is typed in once, never shown again
  and never logged, and it is removed from any error message.
* **What leaves your machine is said on the page.** With a hosted model, your question and the
  numbers the functions return for it are sent to that provider. With a model on your own
  network, nothing leaves it. Nothing else in Odeda is ever sent.
* **It cannot change anything.** The assistant reads through a read-only connection to the
  database. It can look things up; it cannot sync, edit or delete.
* **Bounded.** A conversation sends only its last 24 messages, a question is limited to 4000
  characters, one question makes at most ten rounds of function calls, and the app answers
  at most 60 questions an hour, so a stuck page cannot run up a bill.
* **The public demo has no assistant**, since someone else would pay for it.

## The functions

| Function | Answers |
|---|---|
| `overview` | what data there is: span, sports, volume, weight and sleep records |
| `weekly_summary` | the last N weeks: runs, km, hours, load, heart rate, resting HR, HRV, sleep |
| `personal_bests` | best time at each standard distance, optionally since a date |
| `efforts_over_time` | the best effort at one distance in each year |
| `compare_periods` | two periods side by side: volume, pace, heart rate, efficiency, temperature, load, weight, resting HR, HRV, sleep |
| `weather_effect` | what heat costs your pace and heart rate |
| `load_status` | fitness, fatigue, form and the weekly ramp |
| `health_trend` | weight, resting HR, HRV, sleep or VO2max by month |
| `find_activities` | activities of a sport in a date, distance or name window, by newest, fastest or longest, with the ids the functions below take |
| `plan_status` | the plan you follow, the goal race and the recent weeks against it |

**One run, in depth**

| Function | Answers |
|---|---|
| `activity_detail` | one activity in full (no id means the latest): totals, heart-rate zones, km splits in moving time, first half against second, efficiency, aerobic decoupling, weather, gear, route, the plan session it answered, and what you came into it with (sleep, resting heart rate, the week before) |
| `activity_intervals` | the run's intervals. With a structured workout on the watch, each lap is judged against its step: planned length, target pace, heart rate or cadence, share of time on target. Without one, the faster and slower stretches are read from the speed stream: how many, how long, how fast, whether they faded |
| `activity_detail` (power and form) | when the watch recorded them: power, ground contact, bounce, stride, stamina, Garmin's load and power zones |
| `run_walk`, `run_walk_history` | Garmin's run and walk stretches for a run or over time, and how many held an intended pattern; rough at slow paces, and a recorded workout's laps win |
| `garmin_scores` | Garmin's own race predictions, readiness and factors, load balance and other scores beside Odeda's, and its heart-rate zone setup with how it changed |
| `interval_history` | structured workouts over time, each reduced to how many laps met their target |
| `similar_activities` | a run against your others of about the same distance: where its pace ranks, the typical pace and heart rate, pace at the same heart rate |

**How things change**

| Function | Answers |
|---|---|
| `activity_series` | sessions, km, pace, heart rate, cadence, efficiency, climb and load by week, month, quarter or year, filtered by date, distance or heart rate (runs at the same effort over the months show fitness) |
| `hr_zone_mix` | time in each heart-rate zone by period, and the easy share |
| `habits` | when you train (weekday, hour, month) and consistency |
| `routes_summary` | the routes you repeat, with attempts and best time; one route's every attempt |
| `gear_status` | shoes and bikes with distance, first and last use, retirement limit, and the service items due |
| `service_status` | bike maintenance: each service item with status, km and days left, chain wear, and the recent service log |

**Recovery, body and the goal**

| Function | Answers |
|---|---|
| `recovery_detail` | day by day or by week: sleep and its stages, resting heart rate, HRV, stress, body battery, steps, readiness |
| `readiness_now` | today's readiness and what it is made of |
| `body_trend` | weight and body fat by month, weigh-in consistency, speed against weight |
| `race_outlook` | days to go, projected finish and its range, fitness against what the plan needs, form on race day, taper, where you stand against the plan |
| `race_weather` | race-morning weather (typical for the date, or the forecast) and what your heat curve says it adds to the finish |
| `plan_upcoming` | the sessions still to come in the next days |
| `lab_results` | the blood tests and other results you entered: latest, previous, change, whether inside the lab's printed range, your own target, and one test's whole history. Numbers only, no diagnosis. A question sent to a hosted model carries these values with it; the report files are never readable |
| `catchup_path` | a suggested path to race day from what you really run: weekly km on a +10% ramp, the long run's build capped at the plan's, the figure it can reach, what to skip first, and a warning for a +15% jump |

**For a question nothing above answers**

| Function | Answers |
|---|---|
| `describe_data` | the tables a query can read, their columns and units |
| `run_query` | one read-only SQL SELECT over them: at most 200 rows, five seconds. The database itself refuses anything that writes, and positions (latitude, longitude, route shapes) and the sync archives, settings and login sessions cannot be read at all, so a question sent to a hosted model never carries where you live |

## What it can and cannot tell you

* **"Why" is a hypothesis.** `compare_periods` shows what moved between two stretches. When pace
  fell, heart rate stayed level and weight rose, that points somewhere; it does not prove a
  cause, and it says how many runs and weigh-ins each period rests on.
* **It is only as good as the data.** Rides and swims are thinner than runs in most histories,
  and a check on the numbers is worth making before acting on them.
* **A run with no structured workout has no plan to be faithful to.** A run/walk done by feel, or a
  club session, has no laps or targets on the watch. The assistant reads the faster and slower
  stretches from the speed stream and describes them; it does not know what you meant to do, so
  tell it ("I tried 4 minutes running, 1 walking") and it will compare.
* **A small model is a weaker reader.** A model with less judgment picks the wrong function more
  often and explains causes less carefully.
