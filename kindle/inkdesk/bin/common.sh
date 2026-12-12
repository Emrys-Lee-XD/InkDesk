#!/bin/sh
# Shared helpers for InkDesk Kindle Thin Client (POSIX sh / BusyBox safe)

EXT_DIR="/mnt/us/extensions/inkdesk"
CACHE_DIR="$EXT_DIR/cache"
CACHE_IMG="$CACHE_DIR/last_valid.png"
LAST_FRAME_FILE="$CACHE_DIR/last_frame_id"
LOG_FILE="$EXT_DIR/inkdesk.log"

WORK_DIR="/var/tmp/inkdesk"
MANIFEST_TMP="$WORK_DIR/manifest.json.tmp"
FRAME_TMP="$WORK_DIR/frame.png.tmp"
PID_FILE="$WORK_DIR/worker.pid"
FBINK="$WORK_DIR/fbink"

ACTIVE_POLL_SECONDS="${FALLBACK_POLL_SECONDS:-300}"
ACTIVE_NIGHT_PAUSED="false"

setup_env() {
    mkdir -p "$WORK_DIR" "$CACHE_DIR" 2>/dev/null || mkdir -p "$WORK_DIR"
    if [ ! -x "$FBINK" ]; then
        if [ -f "/mnt/us/libkh/bin/fbink" ]; then
            cp -f "/mnt/us/libkh/bin/fbink" "$FBINK"
        elif [ -f "/mnt/us/koreader/fbink" ]; then
            cp -f "/mnt/us/koreader/fbink" "$FBINK"
        fi
        chmod 755 "$FBINK" 2>/dev/null || true
    fi
}

log() {
    MSG="[$(date '+%Y-%m-%d %H:%M:%S')] $*"
    if [ -d "$EXT_DIR" ] && [ -w "$EXT_DIR" ]; then
        echo "$MSG" >> "$LOG_FILE"
        LINES=$(wc -l < "$LOG_FILE" 2>/dev/null || echo 0)
        if [ "$LINES" -gt 300 ] 2>/dev/null; then
            tail -n 200 "$LOG_FILE" > "$LOG_FILE.tmp" 2>/dev/null && mv "$LOG_FILE.tmp" "$LOG_FILE" 2>/dev/null || true
        fi
    fi
}

ensure_wifi() {
    STATE=$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)
    if [ "$STATE" = "CONNECTED" ]; then
        return 0
    fi
    log "Wi-Fi state=$STATE, enabling wireless..."
    lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null || true
    ELAPSED=0
    LIMIT=${WIFI_TIMEOUT:-25}
    while [ "$ELAPSED" -lt "$LIMIT" ]; do
        sleep 1
        ELAPSED=$((ELAPSED + 1))
        STATE=$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)
        if [ "$STATE" = "CONNECTED" ]; then
            log "Wi-Fi connected after ${ELAPSED}s"
            return 0
        fi
    done
    log "Wi-Fi connection timed out after ${LIMIT}s (state=$STATE)"
    return 1
}

http_get() {
    TARGET_URL="$1"
    OUT_FILE="$2"
    if command -v curl >/dev/null 2>&1; then
        curl -fsS --connect-timeout 8 --max-time 20 -o "$OUT_FILE" "$TARGET_URL" 2>/dev/null
        return $?
    elif command -v wget >/dev/null 2>&1; then
        wget -q -T 15 -O "$OUT_FILE" "$TARGET_URL" 2>/dev/null
        return $?
    fi
    return 1
}

http_post() {
    TARGET_URL="$1"
    if command -v curl >/dev/null 2>&1; then
        curl -fsS --connect-timeout 8 --max-time 15 -X POST -o /dev/null "$TARGET_URL" 2>/dev/null
        return $?
    elif command -v wget >/dev/null 2>&1; then
        wget -q -T 15 --post-data="" -O /dev/null "$TARGET_URL" 2>/dev/null
        return $?
    fi
    return 1
}

json_get_str() {
    FILE="$1"
    KEY="$2"
    sed -n "s/.*\"$KEY\"[[:space:]]*:[[:space:]]*\"\([^\"]*\)\".*/\1/p" "$FILE" | head -n 1
}

json_get_num() {
    FILE="$1"
    KEY="$2"
    sed -n "s/.*\"$KEY\"[[:space:]]*:[[:space:]]*\([0-9][0-9]*\).*/\1/p" "$FILE" | head -n 1
}

json_get_bool() {
    FILE="$1"
    KEY="$2"
    sed -n "s/.*\"$KEY\"[[:space:]]*:[[:space:]]*\(true\|false\).*/\1/p" "$FILE" | head -n 1
}

validate_image_url() {
    URL_PATH="$1"
    case "$URL_PATH" in
        /v1/frames/*.png) ;;
        *) return 1 ;;
    esac
    case "$URL_PATH" in
        *..*|*" "*|*"	"*) return 1 ;;
    esac
    return 0
}

verify_png_file() {
    FILE="$1"
    EXPECTED_SHA="$2"
    [ -s "$FILE" ] || return 1

    SIZE=$(wc -c < "$FILE" 2>/dev/null | tr -dc '0-9')
    MAX_BYTES=${MAX_IMAGE_BYTES:-2097152}
    if [ -z "$SIZE" ] || [ "$SIZE" -le 8 ] || [ "$SIZE" -gt "$MAX_BYTES" ]; then
        log "Image size check failed (size=$SIZE)"
        return 1
    fi

    if command -v od >/dev/null 2>&1; then
        MAGIC=$(dd if="$FILE" bs=1 count=4 2>/dev/null | od -An -tx1 | tr -d ' \n')
        if [ "$MAGIC" != "89504e47" ]; then
            log "Invalid PNG signature: $MAGIC"
            return 1
        fi
    fi

    if [ -n "$EXPECTED_SHA" ] && command -v sha256sum >/dev/null 2>&1; then
        ACTUAL_SHA=$(sha256sum "$FILE" 2>/dev/null | awk '{print $1}')
        if [ "$ACTUAL_SHA" != "$EXPECTED_SHA" ]; then
            log "SHA-256 mismatch (expected=$EXPECTED_SHA actual=$ACTUAL_SHA)"
            return 1
        fi
    fi
    return 0
}

render_cached_frame() {
    if [ ! -x "$FBINK" ]; then
        log "FBInk binary missing at $FBINK"
        return 1
    fi
    if [ ! -s "$CACHE_IMG" ]; then
        return 1
    fi
    "$FBINK" -q -c -f -g "file=$CACHE_IMG,w=600,h=800,halign=center,valign=center"
    return $?
}

sync_once() {
    FORCE_RENDER="${1:-0}"
    LAST_ID=""
    if [ -f "$LAST_FRAME_FILE" ]; then
        LAST_ID=$(cat "$LAST_FRAME_FILE" 2>/dev/null | tr -d '\r\n')
    fi

    for BASE in $SERVER_BASES; do
        rm -f "$MANIFEST_TMP"
        if ! http_get "${BASE}/v1/display/current.json" "$MANIFEST_TMP"; then
            continue
        fi
        [ -s "$MANIFEST_TMP" ] || continue

        FRAME_ID=$(json_get_str "$MANIFEST_TMP" "frame_id")
        IMAGE_URL=$(json_get_str "$MANIFEST_TMP" "image_url")
        SHA256=$(json_get_str "$MANIFEST_TMP" "sha256")
        POLL_SEC=$(json_get_num "$MANIFEST_TMP" "next_poll_seconds")
        NIGHT_PAUSED=$(json_get_bool "$MANIFEST_TMP" "night_paused")

        if [ -n "$POLL_SEC" ] && [ "$POLL_SEC" -ge 30 ] 2>/dev/null && [ "$POLL_SEC" -le 3600 ] 2>/dev/null; then
            ACTIVE_POLL_SECONDS="$POLL_SEC"
        fi
        if [ -n "$NIGHT_PAUSED" ]; then
            ACTIVE_NIGHT_PAUSED="$NIGHT_PAUSED"
        fi

        if [ -z "$FRAME_ID" ] || ! validate_image_url "$IMAGE_URL"; then
            log "Rejected invalid manifest from $BASE (frame_id=$FRAME_ID image_url=$IMAGE_URL)"
            rm -f "$MANIFEST_TMP"
            continue
        fi

        if [ "$FRAME_ID" = "$LAST_ID" ] && [ -s "$CACHE_IMG" ] && [ "$FORCE_RENDER" != "1" ]; then
            log "Frame unchanged ($FRAME_ID); skipping download & refresh"
            rm -f "$MANIFEST_TMP"
            return 0
        fi

        rm -f "$FRAME_TMP"
        if ! http_get "${BASE}${IMAGE_URL}" "$FRAME_TMP"; then
            log "Failed downloading ${BASE}${IMAGE_URL}"
            rm -f "$FRAME_TMP" "$MANIFEST_TMP"
            continue
        fi

        if ! verify_png_file "$FRAME_TMP" "$SHA256"; then
            log "Frame verification failed for $FRAME_ID; preserving cached frame"
            rm -f "$FRAME_TMP" "$MANIFEST_TMP"
            return 1
        fi

        mv -f "$FRAME_TMP" "$CACHE_IMG"
        echo "$FRAME_ID" > "$LAST_FRAME_FILE"
        rm -f "$MANIFEST_TMP"

        if render_cached_frame; then
            log "Displayed frame=$FRAME_ID (poll=${ACTIVE_POLL_SECONDS}s night=$ACTIVE_NIGHT_PAUSED)"
            return 0
        fi
        return 1
    done

    log "All servers unreachable; preserving last cached frame"
    if [ "$FORCE_RENDER" = "1" ] && [ -s "$CACHE_IMG" ]; then
        render_cached_frame || true
    fi
    return 1
}
