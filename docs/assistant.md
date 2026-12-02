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
  characters, one question makes at most eight rounds of function calls, and the app answers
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
| `find_activities` | activities of a sport in a window, by newest, fastest or longest |
| `plan_status` | the plan you follow, the goal race and the recent weeks against it |

## What it can and cannot tell you

* **"Why" is a hypothesis.** `compare_periods` shows what moved between two stretches. When pace
  fell, heart rate stayed level and weight rose, that points somewhere; it does not prove a
  cause, and it says how many runs and weigh-ins each period rests on.
* **It is only as good as the data.** Rides and swims are thinner than runs in most histories,
  and a check on the numbers is worth making before acting on them.
* **A small model is a weaker reader.** A model with less judgment picks the wrong function more
  often and explains causes less carefully.
