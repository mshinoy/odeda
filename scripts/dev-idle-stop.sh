#!/usr/bin/env bash
# Stops the dev servers (ui-dev, api-dev) once nothing in the checkout has changed for
# IDLE_MIN minutes (default 120), so a forgotten dev view does not keep the box busy.
# Idle means: no file edited under frontend/src, odeda, tests or the plan/docs of the
# checkout the preview is serving (the main one, or a session's worktree: read from the
# ui-dev container's mount, see scripts/dev-preview.sh), and the containers have been up
# at least that long. Run from cron; ask for the preview again with
#   scripts/dev-preview.sh <worktree | branch | session>
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"
IDLE_MIN="${IDLE_MIN:-120}"

running=$(docker ps --format '{{.Names}}' | grep -E '^odeda-(ui|api)-dev$' || true)
[ -z "$running" ] && exit 0

started=$(docker inspect -f '{{.State.StartedAt}}' $running | sort | tail -1)
up_min=$(( ($(date +%s) - $(date -d "$started" +%s)) / 60 ))
[ "$up_min" -lt "$IDLE_MIN" ] && exit 0

# The previewed checkout: what ui-dev has mounted as /app/frontend.
src=$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/app/frontend"}}{{.Source}}{{end}}{{end}}' odeda-ui-dev 2>/dev/null | sed 's#/frontend$##')
[ -d "$src" ] || src="$HERE"
cd "$src"

recent=$(find frontend/src odeda tests scripts PLAN.md CHANGELOG.md README.md docs \
  -type f -mmin "-$IDLE_MIN" -not -path '*/__pycache__/*' -print -quit 2>/dev/null || true)
[ -n "$recent" ] && exit 0

echo "$(date -Is) idle for ${IDLE_MIN} min (serving $src): stopping $(echo $running | tr '\n' ' ')"
# The script of the checkout this file lives in; it also updates the board's Preview line.
"$HERE/scripts/dev-preview.sh" stop
