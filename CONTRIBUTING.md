# Contributing

Thanks for looking. This is a small, self-hosted, single-tenant app and it intends to
stay that way — the fastest way to get a change merged is for it to fit that shape.


Frontend work was planned and tracked in [`docs/history/PLAN-HISTORY.md`](docs/history/PLAN-HISTORY.md), which is also the
history of how it was built; [`frontend/README.md`](frontend/README.md) is the
day-to-day guide — how to run it, what to run before pushing, and how to add a chart
or a map layer.

## How work is planned and tracked

Ideas that are not decided go in [`FUTURE.md`](FUTURE.md). Once decided they become tasks in
[`PLAN.md`](PLAN.md), which is the tracker; a large piece may have its own plan file linked
from there. Releases are recorded in [`CHANGELOG.md`](CHANGELOG.md). Nothing is built without
a row in `PLAN.md`, and its status is updated in the same commit as the work. The full flow
is under "How work moves" in `PLAN.md`.

Whenever code changes, `PLAN.md` changes in the same commit. A git hook checks it: enable it once per
clone with `git config core.hooksPath .githooks`. A commit that changes no behaviour can skip it
with `SKIP_PLAN_CHECK=1`.

## Versions

`MAJOR.MINOR.PATCH`, in [`CHANGELOG.md`](CHANGELOG.md). To release: bump the version in
`pyproject.toml`, `odeda/__init__.py` and `frontend/package.json`, add a
changelog entry, merge to `main`, then tag the merge commit `vMAJOR.MINOR.PATCH` and
push the tag.

## Ground rules

1. **No credentials, tokens or personal data in the repository.** Not in tests, not in
   fixtures, not in a screenshot, not in a commit message. The `.gitignore` covers the
   obvious cases; please check `git diff --staged` before pushing anyway.
2. **One runtime call off the machine.** The app is served from the container; the
   basemap style and tiles (CARTO by default, Mapbox with a token) are the single
   documented exception. Adding a second one needs a good argument in the PR
   description. npm dependencies are fine — they are bundled at build time.
3. **Raw-first ingestion.** Anything fetched is archived verbatim in `raw_documents`
   before it is normalised. Re-parsing must never require re-fetching.
4. **User edits win.** Sync writes `activities`; users write `overrides`. If you add a
   code path where a sync can modify a value the user has set, that is a bug.
5. **Pin dependencies.** `requirements.txt` holds exact versions; `frontend/package-lock.json`
   is committed and the image installs from it with `npm ci`.

### Safety copies of the database

The normal restore point is the app's own backup: `odeda backup` or the **Download backup** button
in Settings. Before a risky change to a live database, a session may also take a safety copy,
named `garmin.db.bak-before-<what>-<YYYYMMDD>` and kept next to the database. Delete it once the
change has been live for a week, keep at most the last two, and delete by exact name, never with
a script that guesses names.

## Setting up

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
pip install -e .

odeda seed --reset       # ~3 years of synthetic data, no account needed
odeda serve --port 8000  # the port the frontend dev proxy expects

cd frontend
npm ci
npm run dev                         # http://localhost:5173, /api proxied to the backend
```

The Vite dev server proxies `/api` to `VITE_API_URL` (default `http://127.0.0.1:8000`),
so the browser sees one origin and the `ga_session` cookie works without CORS. Copy
`frontend/.env.example` to `frontend/.env` to change it or to set the map variables.
`npm run build` writes the production bundle to `odeda/ui/`, which `serve`
then serves; it is gitignored.

You do not need a Garmin account to develop against this. The seeder produces
physiologically coupled data including repeated GPS routes, which is enough to exercise
clustering, segment analysis, gear mileage and every chart.

### The dev preview (one port, one session at a time)

If the app already runs under compose, `scripts/dev-preview.sh` puts the working copy of
**one** checkout on `:5173` (Vite UI plus a dev API), without touching the `app` container.
The box is small (4 CPUs, 7.6 GB), so there is one dev pair, not one per session.

```bash
scripts/dev-preview.sh <worktree path | branch | session name | main>
scripts/dev-preview.sh --keep-data <target>   # keep the data copy (see below)
scripts/dev-preview.sh status
scripts/dev-preview.sh stop
```

**The rule: do not start your own dev servers** (no `npm run dev`, no
`docker compose --profile dev up`, no second port). Ask for the slot with the command above
when your change is ready to look at; it switches the preview to your worktree (about a
minute) and prints the link, `https://shinoyclaw.taild4d37e.ts.net:5173/`, the branch now on the
port and the age of the data. The sessions board's first line, "Preview", says who has it.
When several sessions develop at once the owner says "show session 2" and the slot is
switched; with one dev session, it simply serves that one. A small corner note in the dev
page names the branch (dev only: a build and the demo never show it).

What a switch does: finds the checkout, takes a **fresh copy of prod's database** (SQLite's
online backup run inside the prod container, which only reads; prod's volume is not mounted
in the dev containers at all), recreates `ui-dev` and `api-dev` with that checkout's
`frontend/` and `odeda/`, runs `npm ci` into the shared modules volume if the branch changed
`package-lock.json`, waits until both answer and writes the Preview line on the board. The dev
API has no Garmin tokens and its automatic sync is off, so it cannot sync or touch tokens.
`docker compose --profile dev up -d --no-deps api-dev ui-dev` without the script still serves
the main checkout (`DEV_SRC` unset), on the last snapshot.

**Data tasks.** A migration or backfill runs on the copy, never on prod: the app's own startup
migrations run when the dev API starts, a backfill by hand
(`docker exec odeda-api-dev odeda <command>`). Re-running the switch re-copies prod and discards
the transformation; `--keep-data` switches the source and keeps the transformed copy. Prod is
changed only by the owner's separate deploy.

`:8444` on the tailnet should show the same as `:5173`. It used to point at the dev API's
old built bundle; one command, run by the owner (needs sudo), repoints it:

```bash
sudo tailscale serve --bg --https=8444 http://127.0.0.1:5173
```

`scripts/dev-preview-check.sh` checks a running preview (what it serves, `/api/health`, that prod is
not mounted, no tokens). `scripts/dev-idle-stop.sh` (cron, every two hours) stops the pair
after two idle hours, watching the previewed checkout's files; its log is
`~/garmin-work/logs/dev-idle-stop.log`. To try the UI against a copy outside Docker, see
`scripts/dev-real-data.sh`.

## Tests

```bash
pytest                    # the whole backend suite
pytest tests/test_routes.py -q

cd frontend
npm run typecheck         # tsc, strict
npm run lint              # ESLint: no `any`, no non-null `!`
npm run test              # vitest
npm run build             # what the Docker image runs
```

Run all four before sending a frontend change. There is no browser-level test of the UI
yet; if you say a view works, say that you looked at it.

If you change an API response model in `odeda/api/schemas.py`, regenerate the
TypeScript types and commit the result:

```bash
cd frontend && npm run gen:api       # rewrites src/api/schema.ts
```

No server needed: the document is built from this checkout's code
(`python -m odeda.api.openapi`). It used to be fetched from a backend on port
8000, which on a machine running the container read the **deployed** build instead and
deleted the types for everything the branch had just added. To inspect what a running
server really serves, set `GA_OPENAPI_URL`; it warns that it did.

Tests that assert on maths (TRIMP, CTL/ATL/TSB, Riegel, route clustering, gear totals,
override precedence) should assert against a hand-derived expected value with the
derivation in a comment, not against whatever the code currently returns.

## Adding an editable field

Two lines: an entry in `FIELDS` in `odeda/db/fields.py`, and the matching
attribute on `ActivityRow` in `odeda/api/schemas.py`:

```python
EditableField(
    name="shoes_felt_flat",
    type="bool",
    base_column=None,          # None = a field Garmin never supplies
    label="Shoes felt flat",
    editor="bool",
),
```

```python
shoes_felt_flat: int | None = None
```

The `v_activities` view, validation and the UI editor are all generated from the
registry. The response model is declared explicitly so the API only changes on purpose;
`test_activity_row_declares_every_view_column` fails with the missing name if you forget
it. Then run `npm run gen:api` in `frontend/` to pick it up in the TypeScript types. `PRAGMA user_version` carries a fingerprint of it, so the view
rebuilds itself on next start. If you find yourself editing the view DDL by hand,
something has gone wrong.

## Adding a route-clustering improvement

`analytics/routes.py` is a heuristic and known to be imperfect. If you change the
matching, please add a test with two hand-built tracks (see `tests/test_routes.py` for
the pattern) that pins down the behaviour you intended — especially a *negative* case,
because the failure mode that matters is two different routes being merged.

## Style

* Comments explain **why**, not what. If a line needs a comment to say what it does,
  rewrite the line.
* Match the surrounding code. In `frontend/`: TypeScript strict, server state through
  TanStack Query, UI state in the Zustand store, and numbers turn into strings only in
  `src/lib/format.ts`. `npm run format` applies Prettier.
* Keep functions small enough to read in one screen.

## Reporting a problem

Garmin's API is unofficial and moves without notice. If ingestion breaks, the useful
report includes the output of:

```bash
odeda doctor
```

which reports versions, paths and endpoint health — and no credentials.
