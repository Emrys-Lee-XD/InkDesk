#!/bin/sh
# Sync and render current InkDesk frame once without stopping Kindle UI

EXT_DIR="/mnt/us/extensions/inkdesk"
. "$EXT_DIR/config.sh"
. "$EXT_DIR/bin/common.sh"

setup_env
log "Test Sync Once triggered"
ensure_wifi || true

if ! sync_once 1; then
    if ! get_cached_image_path >/dev/null 2>&1 && [ -x "$FBINK" ]; then
        "$FBINK" -q -c -f -m -y 5 "InkDesk: Cannot reach Mac server" 2>/dev/null || true
    fi
fi
