#!/bin/sh
# Request server to advance to next artwork and display once without stopping Kindle UI

EXT_DIR="${EXT_DIR:-/mnt/us/extensions/inkdesk}"
. "$EXT_DIR/config.sh"
. "$EXT_DIR/bin/common.sh"

setup_env
log "Next Artwork triggered"
ensure_wifi || true

CTRL_OK=0
for BASE in $SERVER_BASES; do
    if http_post "${BASE}/v1/control/next"; then
        CTRL_OK=1
        break
    fi
done

if [ "$CTRL_OK" -ne 1 ]; then
    log "Control request failed (check CONTROL_TOKEN or network)"
    if [ -x "$FBINK" ]; then
        "$FBINK" -q -c -f -m -y 5 "InkDesk: Control failed (check token/network)" 2>/dev/null || true
    fi
    exit 1
fi

if ! sync_once 1; then
    if ! get_cached_image_path >/dev/null 2>&1 && [ -x "$FBINK" ]; then
        "$FBINK" -q -c -f -m -y 5 "InkDesk: Cannot reach Mac server" 2>/dev/null || true
    fi
    exit 1
fi
