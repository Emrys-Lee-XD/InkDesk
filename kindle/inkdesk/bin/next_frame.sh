#!/bin/sh
# Request server to advance to next artwork and display once without stopping Kindle UI

EXT_DIR="/mnt/us/extensions/inkdesk"
. "$EXT_DIR/config.sh"
. "$EXT_DIR/bin/common.sh"

setup_env
log "Next Artwork triggered"
ensure_wifi || true

for BASE in $SERVER_BASES; do
    if http_post "${BASE}/v1/control/next"; then
        break
    fi
done

if ! sync_once 1; then
    if [ ! -s "$CACHE_IMG" ] && [ -x "$FBINK" ]; then
        "$FBINK" -q -c -f -m -y 5 "InkDesk: Cannot reach Mac server" 2>/dev/null || true
    fi
fi
