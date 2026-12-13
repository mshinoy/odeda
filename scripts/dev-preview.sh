#!/usr/bin/env bash
# The dev preview: ONE port (:5173) showing the working copy of ONE chosen session.
#
#   scripts/dev-preview.sh <worktree path | branch | session name | main>
#   scripts/dev-preview.sh --keep-data <target>   # keep the data copy (a data task's transformed one)
#   scripts/dev-preview.sh status
#   scripts/dev-preview.sh stop
#
# What a switch does (about a minute; longer when the branch changed the lockfile):
#   1. Finds the checkout: a path, a branch, a worktree folder name, or a name on the
#      sessions board. `main` is the main checkout.
#   2. Snapshots prod's database through the prod container (SQLite online backup, prod
#      only read) into ~/.cache/odeda-preview/seed. Skipped with --keep-data.
#   3. Recreates the two dev containers (ui-dev = Vite, api-dev = the API) with that
#      checkout's frontend/ and odeda/ mounted. api-dev copies the snapshot into its own
#      volume, has no Garmin tokens and does not sync. Prod is never written.
#   4. Waits until both answer, then prints the link, the branch and the data copy time,
#      and writes a "Preview" line at the top of the sessions board.
# Bind mounts are fixed when a container starts, which is why a switch recreates both.
# A data task runs its migration or backfill on the copy (never on prod): switch with
# --keep-data afterwards so the transformed copy survives.
#
# Environment: GA_UI_DEV_PORT (5173), GA_API_DEV_PORT (8001), GA_DEV_SEED, GA_PREVIEW_HOST,
# GA_BOARD (the board file), GA_PREVIEW_WAIT (seconds, default 420).
set -euo pipefail

SELF="$(cd "$(dirname "$0")/.." && pwd)"
MAIN="$(dirname "$(git -C "$SELF" rev-parse --path-format=absolute --git-common-dir)")"
UI_PORT="${GA_UI_DEV_PORT:-5173}"
API_PORT="${GA_API_DEV_PORT:-8001}"
HOST="${GA_PREVIEW_HOST:-shinoyclaw.taild4d37e.ts.net}"
SEED="${GA_DEV_SEED:-$HOME/.cache/odeda-preview/seed}"
WORK="${GA_WORK_DIR:-$HOME/garmin-work}"
BOARD="${GA_BOARD:-$WORK/SESSIONS.md}"
WAIT="${GA_PREVIEW_WAIT:-420}"
PROD="odeda"
NODE_VOL="garmin-analytics_ui-dev-node-modules"
DATA_VOL="garmin-analytics_api-dev-data"

compose() {
  docker compose -p garmin-analytics --project-directory "$MAIN" -f "$SELF/docker-compose.yml" --profile dev "$@"
}
die() { echo "dev-preview: $*" >&2; exit 1; }
fmt_time() { date -d "$1" '+%Y-%m-%d %H:%M %Z' 2>/dev/null || echo "$1"; }

# --- the board's Preview line ---------------------------------------------------------
board_line() {
  [ -f "$BOARD" ] || return 0
  python3 - "$BOARD" "$1" <<'PY'
import sys
path, line = sys.argv[1], "**Preview (:5173):** " + sys.argv[2]
lines = open(path).read().split("\n")
for i, l in enumerate(lines):
    if l.startswith("**Preview"):
        lines[i] = line
        break
else:
    lines[1:1] = ["", line]
open(path, "w").write("\n".join(lines))
PY
}

# --- what is on the port now (read from the container, not from a note) ---------------
current_src() {
  docker inspect -f '{{range .Mounts}}{{if eq .Destination "/app/frontend"}}{{.Source}}{{end}}{{end}}' odeda-ui-dev 2>/dev/null \
    | sed 's#/frontend$##'
}
branch_of() {
  local b; b="$(git -C "$1" rev-parse --abbrev-ref HEAD 2>/dev/null || echo '?')"
  [ "$b" = HEAD ] && b="detached $(git -C "$1" rev-parse --short HEAD)"
  echo "$b"
}
volume_file() { # volume, file
  docker run --rm --entrypoint cat -v "$1:/d:ro" odeda:latest "/d/$2" 2>/dev/null || true
}
running() { docker ps --format '{{.Names}}' | grep -qx "$1"; }
activities() {
  docker exec odeda-api-dev python -c "
import sqlite3
print(sqlite3.connect('file:/data/garmin.db?mode=ro', uri=True).execute('SELECT count(*) FROM activities').fetchone()[0])" 2>/dev/null || echo '?'
}

cmd_status() {
  if ! running odeda-ui-dev || ! running odeda-api-dev; then
    echo "Preview: stopped (scripts/dev-preview.sh <target> starts it)"; return 0
  fi
  local src; src="$(current_src)"
  local health; health="$(curl -sf -m 5 "http://127.0.0.1:$UI_PORT/api/health" >/dev/null && echo ok || echo 'NOT answering')"
  echo "Preview:  https://$HOST:$UI_PORT/"
  echo "Branch:   $(branch_of "$src")"
  echo "Source:   $src"
  echo "Data:     $(activities) activities, copy of prod from $(fmt_time "$(volume_file "$DATA_VOL" copied_at)")"
  echo "API:      $health (through :$UI_PORT/api/health)"
}

cmd_stop() {
  compose stop api-dev ui-dev
  board_line "stopped ($(date '+%Y-%m-%d %H:%M %Z')). Ask for it with scripts/dev-preview.sh <target>."
  echo "Preview stopped. The data copy is kept in the api-dev volume."
}

# --- finding the checkout ------------------------------------------------------------
resolve() {
  local arg="$1" path="" cands=()
  if [ "$arg" = main ] || [ "$arg" = "$MAIN" ]; then echo "$MAIN"; return; fi
  if [ -d "$arg/frontend" ] && [ -d "$arg/odeda" ]; then (cd "$arg" && pwd); return; fi
  # worktrees: "path<TAB>branch"
  local wts; wts="$(git -C "$MAIN" worktree list --porcelain | awk '
    /^worktree /{p=substr($0,10)} /^branch /{b=substr($0,8); sub("refs/heads/","",b); print p "\t" b}')"
  local needle; needle="$(echo "$arg" | tr 'A-Z' 'a-z')"
  # exact branch or folder name, then substring, then a row of the sessions board
  cands=($(echo "$wts" | awk -F'\t' -v n="$needle" '{k=split($1,a,"/")} tolower($2)==n || tolower(a[k])==n {print $1}'))
  if [ ${#cands[@]} -eq 0 ]; then
    cands=($(echo "$wts" | awk -F'\t' -v n="$needle" 'index(tolower($1),n) || index(tolower($2),n) {print $1}'))
  fi
  if [ ${#cands[@]} -eq 0 ] && [ -f "$BOARD" ]; then
    local tok
    for tok in $(grep -i -F -- "$arg" "$BOARD" | grep -o '`[^`]*`' | tr -d '`' | sed 's#.*/##'); do
      cands+=($(echo "$wts" | awk -F'\t' -v n="$tok" '{k=split($1,a,"/")} $2==n || a[k]==n {print $1}'))
    done
    cands=($(printf '%s\n' "${cands[@]}" | sort -u))
  fi
  if [ ${#cands[@]} -eq 1 ]; then echo "${cands[0]}"; return; fi
  {
    if [ ${#cands[@]} -eq 0 ]; then echo "dev-preview: no checkout matches '$arg'."; else echo "dev-preview: '$arg' matches more than one checkout: ${cands[*]}"; fi
    echo "Checkouts:"; echo "$wts" | awk -F'\t' '{printf "  %-60s %s\n",$1,$2}'
  } >&2
  exit 2
}

# --- the snapshot of prod --------------------------------------------------------------
snapshot() {
  running "$PROD" || die "the prod container '$PROD' is not running; it is the source of the data copy."
  mkdir -p "$SEED"; chmod 711 "$(dirname "$SEED")" "$SEED"
  # In the prod container, prod's file is only opened read-only. The snapshot is written to
  # /tmp there, switched out of WAL mode (a read-only mount cannot hold a WAL database's
  # shared-memory file), and carried out with docker cp.
  docker exec "$PROD" python -c "
import sqlite3
src = sqlite3.connect('file:/data/garmin.db?mode=ro', uri=True)
dst = sqlite3.connect('/tmp/odeda-preview-snapshot.db')
src.backup(dst)
dst.execute('PRAGMA journal_mode=DELETE')
print(dst.execute('SELECT count(*) FROM activities').fetchone()[0])
dst.close()" > "$SEED/.count"
  docker cp "$PROD:/tmp/odeda-preview-snapshot.db" "$SEED/garmin.db.new" >/dev/null
  docker exec "$PROD" rm -f /tmp/odeda-preview-snapshot.db
  chmod 644 "$SEED/garmin.db.new"
  mv "$SEED/garmin.db.new" "$SEED/garmin.db"
  date -Is > "$SEED/taken_at"; chmod 644 "$SEED/taken_at"
}

# --- switching -------------------------------------------------------------------------
cmd_switch() {
  local keep="$1" target="$2"
  local src; src="$(resolve "$target")"
  [ -d "$src/frontend" ] && [ -d "$src/odeda" ] || die "$src has no frontend/ and odeda/."
  local branch; branch="$(branch_of "$src")"
  echo "Switching the preview to: $branch  ($src)"

  local t0=$SECONDS data_at
  if [ "$keep" = 1 ]; then
    data_at="$(volume_file "$DATA_VOL" copied_at)"
    [ -n "$data_at" ] || die "--keep-data, but there is no data copy yet: run once without it."
    echo "Keeping the current data copy (from $(fmt_time "$data_at"))."
  else
    echo "Taking a fresh copy of prod's database..."
    snapshot
    data_at="$(cat "$SEED/taken_at")"
    echo "  snapshot of prod: $(cat "$SEED/.count") activities, $((SECONDS - t0)) s"
  fi

  # node_modules is the shared volume; a branch with another lockfile needs npm ci.
  local want have
  want="$(sha256sum "$src/frontend/package-lock.json" | cut -d' ' -f1)"
  have="$(volume_file "$NODE_VOL" .lock-hash)"
  [ "$want" = "$have" ] || echo "This branch's package-lock.json differs from the installed modules: ui-dev runs npm ci first (a minute or two)."

  export DEV_SRC="$src" PREVIEW_BRANCH="$branch" PREVIEW_DATA="data from prod, $(fmt_time "$data_at")" GA_KEEP_DATA="$keep"
  compose up -d --no-deps --force-recreate api-dev ui-dev 2>&1 | sed 's/^/  /'

  echo "Waiting for the preview (up to ${WAIT} s)..."
  local deadline=$((SECONDS + WAIT))
  until curl -sf -m 5 "http://127.0.0.1:$API_PORT/api/health" >/dev/null &&
        curl -sf -m 5 "http://127.0.0.1:$UI_PORT/api/health" >/dev/null &&
        curl -sf -m 5 "http://127.0.0.1:$UI_PORT/" >/dev/null; do
    if [ $SECONDS -ge $deadline ]; then
      echo "--- ui-dev log ---" >&2; docker logs --tail 20 odeda-ui-dev >&2 || true
      echo "--- api-dev log ---" >&2; docker logs --tail 20 odeda-api-dev >&2 || true
      die "not healthy after ${WAIT} s."
    fi
    running odeda-api-dev || { docker logs --tail 20 odeda-api-dev >&2; die "api-dev stopped."; }
    sleep 3
  done

  local n; n="$(activities)"
  board_line "branch \`$branch\` (\`${src#"$MAIN"/}\`) · $n activities, copy of prod from $(fmt_time "$data_at") · switched $(date '+%Y-%m-%d %H:%M %Z') · https://$HOST:$UI_PORT/"
  cat <<EOF

Preview ready in $((SECONDS - t0)) s.
  Link:    https://$HOST:$UI_PORT/
  Branch:  $branch
  Source:  $src
  Data:    $n activities, copy of prod from $(fmt_time "$data_at")$( [ "$keep" = 1 ] && echo ' (kept, not refreshed)')
  The API cannot sync from Garmin; prod was only read.
EOF
}

keep=0
while [ $# -gt 0 ]; do
  case "$1" in
    --keep-data) keep=1; shift ;;
    -h|--help) sed -n '2,/^set -euo/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
    status) cmd_status; exit 0 ;;
    stop) cmd_stop; exit 0 ;;
    *) break ;;
  esac
done
[ $# -eq 1 ] || die "usage: scripts/dev-preview.sh [--keep-data] <worktree | branch | session | main> | status | stop"
cmd_switch "$keep" "$1"
