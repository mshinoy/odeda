#!/usr/bin/env bash
# Checks the running dev preview against what it should be (see scripts/dev-preview.sh):
#   scripts/dev-preview-check.sh [expected checkout path]
# Exits non-zero on the first thing that is wrong. Run it after a switch; it changes nothing.
set -euo pipefail
UI="${GA_UI_DEV_PORT:-5173}"
want="${1:-}"
fail() { echo "FAIL: $*" >&2; exit 1; }

mount_of() { docker inspect -f "{{range .Mounts}}{{if eq .Destination \"$2\"}}{{.Source}}{{end}}{{end}}" "$1"; }

ui_src="$(mount_of odeda-ui-dev /app/frontend)"; ui_src="${ui_src%/frontend}"
api_src="$(mount_of odeda-api-dev /src/odeda)"; api_src="${api_src%/odeda}"
[ -n "$ui_src" ] || fail "ui-dev is not running"
[ "$ui_src" = "$api_src" ] || fail "ui-dev serves $ui_src but api-dev serves $api_src"
[ -z "$want" ] || [ "$ui_src" = "$(cd "$want" && pwd)" ] || fail "the preview serves $ui_src, not $want"

curl -sf -m 5 "http://127.0.0.1:$UI/api/health" | grep -q '"status":"ok"' || fail "/api/health through :$UI"
curl -sf -m 5 "http://127.0.0.1:$UI/" >/dev/null || fail ":$UI does not answer"
# The checkout's own source file is what Vite serves (a SPA fallback would be HTML).
curl -sf -m 5 "http://127.0.0.1:$UI/src/main.tsx" | grep -q 'createRoot' || fail "Vite does not serve $ui_src/frontend/src/main.tsx"

# Prod is never mounted into the dev API, and the API holds no Garmin tokens.
docker inspect -f '{{range .Mounts}}{{.Name}} {{end}}' odeda-api-dev | grep -q 'garmin-analytics-data' && fail "api-dev mounts the prod volume"
[ "$(mount_of odeda-api-dev /seed | wc -l)" = 1 ] || fail "api-dev has no /seed mount"
[ -z "$(docker exec odeda-api-dev sh -c 'ls -A /data/tokens | grep -v "^assistant.json$"')" ] || fail "api-dev has token files"

echo "OK: preview serves $ui_src ($(git -C "$ui_src" rev-parse --abbrev-ref HEAD)); API healthy; prod not mounted; no tokens."
