#!/usr/bin/env bash
# Stops the dev servers (ui-dev, api-dev) once nothing in the checkout has changed for
# IDLE_MIN minutes (default 120), so a forgotten dev view does not keep the box busy.
# Idle means: no file edited under frontend/src, odeda, tests or the plan/docs, and the
# containers have been up at least that long. Run from cron; start them again with
#   docker compose --profile dev up -d ui-dev api-dev
set -euo pipefail
cd "$(dirname "$0")/.."
IDLE_MIN="${IDLE_MIN:-120}"

running=$(docker ps --format '{{.Names}}' | grep -E '^odeda-(ui|api)-dev$' || true)
[ -z "$running" ] && exit 0

started=$(docker inspect -f '{{.State.StartedAt}}' $running | sort | tail -1)
up_min=$(( ($(date +%s) - $(date -d "$started" +%s)) / 60 ))
[ "$up_min" -lt "$IDLE_MIN" ] && exit 0

recent=$(find frontend/src odeda tests scripts PLAN.md CHANGELOG.md README.md docs \
  -type f -mmin "-$IDLE_MIN" -not -path '*/__pycache__/*' -print -quit 2>/dev/null || true)
[ -n "$recent" ] && exit 0

echo "$(date -Is) idle for ${IDLE_MIN} min: stopping $(echo $running | tr '\n' ' ')"
docker compose --profile dev stop api-dev ui-dev
