#!/usr/bin/env bash
# Keep the public demo (odeda.run) current: reseed it so its newest activity is today, load the
# rolling plan, and swap it in. Run from cron every other day; see deploy/demo/README.md.
#
#   scripts/demo-refresh.sh            # do it
#   DRY=1 scripts/demo-refresh.sh      # build the new data in a scratch volume, change nothing live
#
# The new data is built in a scratch volume first, so the live demo keeps serving the old data
# while the seed runs (a couple of minutes) and is only down for the few seconds of the swap.
# Synthetic data only: nothing here touches the real `odeda` container or its volume.
set -euo pipefail

IMG=odeda:demo
LIVE_VOL=odeda-demo-data
NEW_VOL=odeda-demo-data-new
CONTAINER=odeda-demo
PORT=8003
HERE="$(cd "$(dirname "$0")" && pwd)"

log() { echo "$(date -Is) demo-refresh: $*"; }
cleanup() { docker rm -f odeda-demo-seed >/dev/null 2>&1 || true; docker volume rm -f "$NEW_VOL" >/dev/null 2>&1 || true; }
trap cleanup EXIT
cleanup

docker volume create "$NEW_VOL" >/dev/null
ENVS=(-e TZ=Asia/Qatar -e GA_DATA_DIR=/data -e GA_DB=/data/garmin.db -e GA_RAW_DIR=/data/raw_archive -e GA_TOKEN_DIR=/data/tokens)

log "seeding"
docker run --rm "${ENVS[@]}" -v "$NEW_VOL":/data "$IMG" seed >/dev/null

log "loading the plan"
docker run -d --name odeda-demo-seed "${ENVS[@]}" -v "$NEW_VOL":/data -p 127.0.0.1:$PORT:8000 "$IMG" serve >/dev/null
for _ in $(seq 1 60); do curl -fs "http://127.0.0.1:$PORT/api/config" >/dev/null && break; sleep 1; done
ODEDA_URL="http://127.0.0.1:$PORT" python3 "$HERE/demo-plan.py" apply | head -3
docker stop -t 20 odeda-demo-seed >/dev/null   # lets SQLite finish and close cleanly
docker rm odeda-demo-seed >/dev/null

if [ "${DRY:-0}" = "1" ]; then log "DRY run: built and checked, live demo untouched"; exit 0; fi

log "swapping"
docker stop -t 20 "$CONTAINER" >/dev/null
docker run --rm -v "$LIVE_VOL":/live -v "$NEW_VOL":/new alpine sh -c \
  'rm -rf /live/* /live/.[!.]* 2>/dev/null; cp -a /new/. /live/'
docker start "$CONTAINER" >/dev/null
for _ in $(seq 1 60); do curl -fs http://127.0.0.1:8002/api/config >/dev/null && break; sleep 1; done
log "done: $(curl -fs http://127.0.0.1:8002/api/config >/dev/null && echo serving || echo NOT SERVING)"

# Rotate the edge's visit log (see scripts/demo-stats.py): keep each refresh's worth, drop 90 days on.
# Done inside the container because nginx writes the files as root.
if docker ps --format '{{.Names}}' | grep -qx odeda-edge; then
  docker exec odeda-edge sh -c '
    cd /var/log/odeda 2>/dev/null || exit 0
    [ -s access.log ] && mv access.log "access.log.$(date +%Y%m%d-%H%M)"
    find . -name "access.log.*" -mtime +90 -delete
    nginx -s reopen' || log "log rotation failed (not fatal)"
fi
