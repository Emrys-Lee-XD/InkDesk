#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
TEMPLATE="${PROJECT_DIR}/launchd/com.inkdesk.server.plist.template"
PLIST_DST="${HOME}/Library/LaunchAgents/com.inkdesk.server.plist"
UID_VAL="$(id -u)"

mkdir -p "${HOME}/Library/LaunchAgents" "${PROJECT_DIR}/runtime/logs"

sed "s|__PROJECT_DIR__|${PROJECT_DIR}|g" "${TEMPLATE}" > "${PLIST_DST}"

launchctl bootout "gui/${UID_VAL}/com.inkdesk.server" 2>/dev/null || true
sleep 1
launchctl bootstrap "gui/${UID_VAL}" "${PLIST_DST}"
echo "Installed and started com.inkdesk.server"
