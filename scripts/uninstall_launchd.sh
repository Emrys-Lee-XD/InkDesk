#!/usr/bin/env bash
set -euo pipefail

PLIST_DST="${HOME}/Library/LaunchAgents/com.inkdesk.server.plist"
UID_VAL="$(id -u)"

launchctl bootout "gui/${UID_VAL}/com.inkdesk.server" 2>/dev/null || true
rm -f "${PLIST_DST}"
echo "Stopped and removed com.inkdesk.server"
