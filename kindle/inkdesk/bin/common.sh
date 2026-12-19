#!/bin/sh
# Shared helpers for InkDesk Kindle Thin Client (POSIX sh / BusyBox safe)

EXT_DIR="${EXT_DIR:-/mnt/us/extensions/inkdesk}"
CACHE_DIR="${CACHE_DIR:-$EXT_DIR/cache}"
CACHE_IMG="${CACHE_IMG:-$CACHE_DIR/last_valid.png}"
LAST_FRAME_FILE="${LAST_FRAME_FILE:-$CACHE_DIR/last_frame_id}"
LOG_FILE="${LOG_FILE:-$EXT_DIR/inkdesk.log}"

WORK_DIR="${WORK_DIR:-/var/tmp/inkdesk}"
MANIFEST_TMP="${MANIFEST_TMP:-$WORK_DIR/manifest.json.tmp}"
FRAME_TMP="${FRAME_TMP:-$WORK_DIR/frame.png.tmp}"
DESYNC_FLAG="${DESYNC_FLAG:-$WORK_DIR/screen_desync}"
PID_FILE="${PID_FILE:-$WORK_DIR/worker.pid}"
EXIT_FLAG="${EXIT_FLAG:-$WORK_DIR/exit_requested}"
ACTIVE_CHILD_PID_FILE="${ACTIVE_CHILD_PID_FILE:-}"
INPUT_DEV_DIR="${INPUT_DEV_DIR:-/dev/input}"
SYS_INPUT_DIR="${SYS_INPUT_DIR:-/sys/class/input}"
FBINK="${FBINK:-$WORK_DIR/fbink}"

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
        echo "$MSG" >> "$LOG_FILE" 2>/dev/null || true
        LINES=$(wc -l < "$LOG_FILE" 2>/dev/null || echo 0)
        if [ "$LINES" -gt 300 ] 2>/dev/null; then
            tail -n 200 "$LOG_FILE" > "$LOG_FILE.tmp" 2>/dev/null && mv "$LOG_FILE.tmp" "$LOG_FILE" 2>/dev/null || true
        fi
    fi
}

ensure_wifi() {
    if [ -n "${EXIT_FLAG:-}" ] && [ -f "$EXIT_FLAG" ]; then
        return 1
    fi
    STATE=$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)
    if [ "$STATE" = "CONNECTED" ]; then
        return 0
    fi
    log "Wi-Fi state=$STATE, enabling wireless..."
    lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null || true
    ELAPSED=0
    LIMIT=${WIFI_TIMEOUT:-25}
    while [ "$ELAPSED" -lt "$LIMIT" ]; do
        if [ -n "${EXIT_FLAG:-}" ] && [ -f "$EXIT_FLAG" ]; then
            return 1
        fi
        sleep 1
        if [ -n "${EXIT_FLAG:-}" ] && [ -f "$EXIT_FLAG" ]; then
            return 1
        fi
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
    TOKEN="${READ_TOKEN:-${CONTROL_TOKEN:-}}"
    if [ -n "${EXIT_FLAG:-}" ] && [ -f "$EXIT_FLAG" ]; then
        return 1
    fi
    CA_FILE="${CA_BUNDLE:-$EXT_DIR/certs/cacert.pem}"
    USE_CA=0
    case "$TARGET_URL" in
        https://*) [ -r "$CA_FILE" ] && USE_CA=1 ;;
    esac
    if command -v curl >/dev/null 2>&1; then
        if [ -n "${ACTIVE_CHILD_PID_FILE:-}" ]; then
            if [ "$USE_CA" -eq 1 ]; then
                if [ -n "$TOKEN" ]; then
                    curl -fsS --cacert "$CA_FILE" --connect-timeout 8 --max-time 20 -H "X-InkDesk-Read-Token: $TOKEN" -o "$OUT_FILE" "$TARGET_URL" 2>/dev/null &
                else
                    curl -fsS --cacert "$CA_FILE" --connect-timeout 8 --max-time 20 -o "$OUT_FILE" "$TARGET_URL" 2>/dev/null &
                fi
            else
                if [ -n "$TOKEN" ]; then
                    curl -fsS --connect-timeout 8 --max-time 20 -H "X-InkDesk-Read-Token: $TOKEN" -o "$OUT_FILE" "$TARGET_URL" 2>/dev/null &
                else
                    curl -fsS --connect-timeout 8 --max-time 20 -o "$OUT_FILE" "$TARGET_URL" 2>/dev/null &
                fi
            fi
            HTTP_PID=$!
            echo "$HTTP_PID" > "$ACTIVE_CHILD_PID_FILE" 2>/dev/null || true
            wait "$HTTP_PID" 2>/dev/null
            RC=$?
            rm -f "$ACTIVE_CHILD_PID_FILE" 2>/dev/null || true
            return $RC
        fi
        if [ "$USE_CA" -eq 1 ]; then
            if [ -n "$TOKEN" ]; then
                curl -fsS --cacert "$CA_FILE" --connect-timeout 8 --max-time 20 -H "X-InkDesk-Read-Token: $TOKEN" -o "$OUT_FILE" "$TARGET_URL" 2>/dev/null
            else
                curl -fsS --cacert "$CA_FILE" --connect-timeout 8 --max-time 20 -o "$OUT_FILE" "$TARGET_URL" 2>/dev/null
            fi
        else
            if [ -n "$TOKEN" ]; then
                curl -fsS --connect-timeout 8 --max-time 20 -H "X-InkDesk-Read-Token: $TOKEN" -o "$OUT_FILE" "$TARGET_URL" 2>/dev/null
            else
                curl -fsS --connect-timeout 8 --max-time 20 -o "$OUT_FILE" "$TARGET_URL" 2>/dev/null
            fi
        fi
        return $?
    elif command -v wget >/dev/null 2>&1; then
        if [ -n "${ACTIVE_CHILD_PID_FILE:-}" ]; then
            if [ -n "$TOKEN" ]; then
                wget -q -T 15 --header="X-InkDesk-Read-Token: $TOKEN" -O "$OUT_FILE" "$TARGET_URL" 2>/dev/null &
            else
                wget -q -T 15 -O "$OUT_FILE" "$TARGET_URL" 2>/dev/null &
            fi
            HTTP_PID=$!
            echo "$HTTP_PID" > "$ACTIVE_CHILD_PID_FILE" 2>/dev/null || true
            wait "$HTTP_PID" 2>/dev/null
            RC=$?
            rm -f "$ACTIVE_CHILD_PID_FILE" 2>/dev/null || true
            return $RC
        fi
        if [ -n "$TOKEN" ]; then
            wget -q -T 15 --header="X-InkDesk-Read-Token: $TOKEN" -O "$OUT_FILE" "$TARGET_URL" 2>/dev/null
        else
            wget -q -T 15 -O "$OUT_FILE" "$TARGET_URL" 2>/dev/null
        fi
        return $?
    fi
    return 1
}

http_post() {
    TARGET_URL="$1"
    TOKEN="${CONTROL_TOKEN:-}"
    CA_FILE="${CA_BUNDLE:-$EXT_DIR/certs/cacert.pem}"
    USE_CA=0
    case "$TARGET_URL" in
        https://*) [ -r "$CA_FILE" ] && USE_CA=1 ;;
    esac
    if command -v curl >/dev/null 2>&1; then
        if [ "$USE_CA" -eq 1 ]; then
            if [ -n "$TOKEN" ]; then
                curl -fsS --cacert "$CA_FILE" --connect-timeout 8 --max-time 15 -H "X-InkDesk-Token: $TOKEN" -X POST -o /dev/null "$TARGET_URL" 2>/dev/null
            else
                curl -fsS --cacert "$CA_FILE" --connect-timeout 8 --max-time 15 -X POST -o /dev/null "$TARGET_URL" 2>/dev/null
            fi
        else
            if [ -n "$TOKEN" ]; then
                curl -fsS --connect-timeout 8 --max-time 15 -H "X-InkDesk-Token: $TOKEN" -X POST -o /dev/null "$TARGET_URL" 2>/dev/null
            else
                curl -fsS --connect-timeout 8 --max-time 15 -X POST -o /dev/null "$TARGET_URL" 2>/dev/null
            fi
        fi
        return $?
    elif command -v wget >/dev/null 2>&1; then
        if [ -n "$TOKEN" ]; then
            wget -q -T 15 --header="X-InkDesk-Token: $TOKEN" --post-data="" -O /dev/null "$TARGET_URL" 2>/dev/null
        else
            wget -q -T 15 --post-data="" -O /dev/null "$TARGET_URL" 2>/dev/null
        fi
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

is_hex64() {
    printf '%s' "$1" | grep -Eq '^[0-9a-fA-F]{64}$'
}

bytes_to_hex() {
    if command -v od >/dev/null 2>&1; then
        od -An -tx1 | tr -d ' \t\r\n' | tr 'A-F' 'a-f'
        return 0
    elif command -v hexdump >/dev/null 2>&1; then
        hexdump -ve '1/1 "%02x"' | tr 'A-F' 'a-f'
        return 0
    fi
    return 1
}

compute_sha256() {
    FILE="$1"
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$FILE" 2>/dev/null | awk '{print $1}' | tr 'A-F' 'a-f'
        return 0
    elif command -v shasum >/dev/null 2>&1; then
        shasum -a 256 "$FILE" 2>/dev/null | awk '{print $1}' | tr 'A-F' 'a-f'
        return 0
    elif command -v openssl >/dev/null 2>&1; then
        openssl dgst -sha256 "$FILE" 2>/dev/null | awk '{print $NF}' | tr 'A-F' 'a-f'
        return 0
    fi
    return 1
}

verify_png_file() {
    FILE="$1"
    EXPECTED_SHA="$2"
    [ -s "$FILE" ] || return 1

    if ! is_hex64 "$EXPECTED_SHA"; then
        log "Missing or invalid SHA-256 in manifest"
        return 1
    fi

    SIZE=$(wc -c < "$FILE" 2>/dev/null | tr -dc '0-9')
    MAX_BYTES=${MAX_IMAGE_BYTES:-2097152}
    if [ -z "$SIZE" ] || [ "$SIZE" -lt 67 ] || [ "$SIZE" -gt "$MAX_BYTES" ]; then
        log "Image size check failed (size=$SIZE)"
        return 1
    fi

    # Verify full 8-byte PNG signature
    SIG=$(dd if="$FILE" bs=1 count=8 2>/dev/null | bytes_to_hex) || {
        log "Missing hex inspection tool (od/hexdump); refusing unverified PNG"
        return 1
    }
    if [ "$SIG" != "89504e470d0a1a0a" ]; then
        log "Invalid PNG signature: $SIG"
        return 1
    fi

    # Verify IHDR chunk: 600x800 (00000258 x 00000320), 8-bit (08), grayscale color type 0 (00)
    IHDR=$(dd if="$FILE" bs=1 skip=12 count=14 2>/dev/null | bytes_to_hex) || return 1
    if [ "$IHDR" != "4948445200000258000003200800" ]; then
        log "Invalid PNG IHDR dimensions/color (got=$IHDR, expected 600x800 L)"
        return 1
    fi

    # Verify IEND chunk trailer (last 8 bytes)
    IEND=$(tail -c 8 "$FILE" 2>/dev/null | bytes_to_hex) || return 1
    if [ "$IEND" != "49454e44ae426082" ]; then
        log "Truncated PNG (missing IEND trailer: $IEND)"
        return 1
    fi

    ACTUAL_SHA=$(compute_sha256 "$FILE") || {
        log "No SHA-256 verification tool available; refusing unverified PNG"
        return 1
    }
    EXPECTED_LOWER=$(printf '%s' "$EXPECTED_SHA" | tr 'A-F' 'a-f')
    if [ "$ACTUAL_SHA" != "$EXPECTED_LOWER" ]; then
        log "SHA-256 mismatch (expected=$EXPECTED_LOWER actual=$ACTUAL_SHA)"
        return 1
    fi
    return 0
}

render_file_with_fbink() {
    IMG_PATH="$1"
    if [ ! -x "$FBINK" ]; then
        log "FBInk binary missing at $FBINK"
        return 1
    fi
    if [ ! -s "$IMG_PATH" ]; then
        return 1
    fi
    "$FBINK" -q -c -f -g "file=$IMG_PATH,w=600,h=800,halign=center,valign=center"
    return $?
}

get_cached_image_path() {
    if [ -f "$LAST_FRAME_FILE" ]; then
        CUR_ID=$(cat "$LAST_FRAME_FILE" 2>/dev/null | tr -d '\r\n')
        if [ -n "$CUR_ID" ] && [ -s "$CACHE_DIR/frame_${CUR_ID}.png" ]; then
            printf '%s\n' "$CACHE_DIR/frame_${CUR_ID}.png"
            return 0
        fi
    fi
    if [ -s "$CACHE_IMG" ]; then
        printf '%s\n' "$CACHE_IMG"
        return 0
    fi
    return 1
}

render_cached_frame() {
    CACHED_PATH=$(get_cached_image_path) || return 1
    render_file_with_fbink "$CACHED_PATH"
}

detect_input_bits() {
    if [ "${INPUT_BITS:-}" = "64" ]; then
        printf '%s\n' "64"
        return 0
    fi
    if [ "${INPUT_BITS:-}" = "32" ]; then
        printf '%s\n' "32"
        return 0
    fi
    case "$(uname -m 2>/dev/null)" in
        *64*) printf '%s\n' "64" ;;
        *) printf '%s\n' "32" ;;
    esac
}

detect_input_event_size() {
    if [ -n "${INPUT_EVENT_SIZE:-}" ]; then
        printf '%s\n' "$INPUT_EVENT_SIZE"
        return 0
    fi
    if [ "$(detect_input_bits)" = "64" ]; then
        printf '%s\n' "24"
    else
        printf '%s\n' "16"
    fi
}

has_key_power_capability() {
    CAPS="$1"
    BITS="${2:-$(detect_input_bits)}"
    [ -n "$CAPS" ] || return 1
    printf '%s\n' "$CAPS" | awk -v bits="$BITS" '
    {
        if (bits == 64) {
            idx = NF - 1
            pos_from_right = 14
        } else {
            idx = NF - 3
            pos_from_right = 6
        }
        if (idx < 1) {
            exit 1
        }
        w = tolower($idx)
        len = length(w)
        if (len < pos_from_right) {
            exit 1
        }
        ch = substr(w, len - pos_from_right + 1, 1)
        if (ch ~ /^[13579bdf]$/) {
            exit 0
        }
        exit 1
    }'
}

detect_power_input_devices() {
    BITS=$(detect_input_bits)
    FOUND=""
    for DEV in "$INPUT_DEV_DIR"/event*; do
        [ -e "$DEV" ] && [ -r "$DEV" ] || continue
        BASE=$(basename "$DEV")
        NAME=""
        if [ -r "$SYS_INPUT_DIR/$BASE/device/name" ]; then
            NAME=$(tr 'A-Z' 'a-z' < "$SYS_INPUT_DIR/$BASE/device/name" 2>/dev/null | tr -d '\r\n')
        fi
        KEY_CAPS=""
        if [ -r "$SYS_INPUT_DIR/$BASE/device/capabilities/key" ]; then
            KEY_CAPS=$(cat "$SYS_INPUT_DIR/$BASE/device/capabilities/key" 2>/dev/null)
        fi
        MATCH=0
        if has_key_power_capability "$KEY_CAPS" "$BITS"; then
            MATCH=1
        else
            case "$NAME" in
                *touch*|*hall*|*mouse*) ;;
                *pwr*|*power*|*onkey*|*gpio-key*|*button*|*keypad*|*mxckpd*)
                    MATCH=1
                    ;;
            esac
        fi
        if [ "$MATCH" = "1" ]; then
            if [ -z "$FOUND" ]; then
                FOUND="$DEV"
            else
                FOUND="$FOUND $DEV"
            fi
        fi
    done
    [ -n "$FOUND" ] && printf '%s\n' "$FOUND"
    return 0
}

detect_touch_input_devices() {
    FOUND=""
    for DEV in "$INPUT_DEV_DIR"/event*; do
        [ -e "$DEV" ] && [ -r "$DEV" ] || continue
        BASE=$(basename "$DEV")
        NAME=""
        if [ -r "$SYS_INPUT_DIR/$BASE/device/name" ]; then
            NAME=$(tr 'A-Z' 'a-z' < "$SYS_INPUT_DIR/$BASE/device/name" 2>/dev/null | tr -d '\r\n')
        fi
        ABS_CAPS=""
        if [ -r "$SYS_INPUT_DIR/$BASE/device/capabilities/abs" ]; then
            ABS_CAPS=$(cat "$SYS_INPUT_DIR/$BASE/device/capabilities/abs" 2>/dev/null | tr -d ' \t\r\n')
        fi
        MATCH=0
        case "$NAME" in
            *power*|*pwr*|*hall*) ;;
            *touch*|*zforce*|*cyttsp*|*mxt*|*elan*|*synaptics*|*goodix*|*focal*|*ts*)
                MATCH=1
                ;;
            *)
                if [ -n "$ABS_CAPS" ] && [ "$ABS_CAPS" != "0" ]; then
                    case "$NAME" in
                        *accel*|*gyro*) ;;
                        *) MATCH=1 ;;
                    esac
                fi
                ;;
        esac
        if [ "$MATCH" = "1" ]; then
            if [ -z "$FOUND" ]; then
                FOUND="$DEV"
            else
                FOUND="$FOUND $DEV"
            fi
        fi
    done
    [ -n "$FOUND" ] && printf '%s\n' "$FOUND"
    return 0
}

sync_once() {
    FORCE_RENDER="${1:-0}"
    LAST_ID=""
    if [ -f "$LAST_FRAME_FILE" ]; then
        LAST_ID=$(cat "$LAST_FRAME_FILE" 2>/dev/null | tr -d '\r\n')
    fi

    for BASE in $SERVER_BASES; do
        if [ -n "${EXIT_FLAG:-}" ] && [ -f "$EXIT_FLAG" ]; then
            rm -f "$FRAME_TMP" "$MANIFEST_TMP"
            return 1
        fi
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

        if [ -n "$POLL_SEC" ] && [ "$POLL_SEC" -ge 30 ] 2>/dev/null && [ "$POLL_SEC" -le 43200 ] 2>/dev/null; then
            ACTIVE_POLL_SECONDS="$POLL_SEC"
        fi
        if [ -n "$NIGHT_PAUSED" ]; then
            ACTIVE_NIGHT_PAUSED="$NIGHT_PAUSED"
        fi

        if [ -z "$FRAME_ID" ] || ! validate_image_url "$IMAGE_URL" || ! is_hex64 "$SHA256"; then
            log "Rejected invalid manifest from $BASE (frame_id=$FRAME_ID image_url=$IMAGE_URL)"
            rm -f "$MANIFEST_TMP"
            continue
        fi

        if [ "$FRAME_ID" = "$LAST_ID" ] && [ "$FORCE_RENDER" != "1" ] && [ ! -f "$DESYNC_FLAG" ] && get_cached_image_path >/dev/null 2>&1; then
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

        if [ -n "${EXIT_FLAG:-}" ] && [ -f "$EXIT_FLAG" ]; then
            rm -f "$FRAME_TMP" "$MANIFEST_TMP"
            return 1
        fi

        # 1. Display from temp file BEFORE committing cache or LAST_FRAME_FILE
        if ! render_file_with_fbink "$FRAME_TMP"; then
            log "FBInk render failed for $FRAME_ID; preserving cache for retry"
            rm -f "$FRAME_TMP" "$MANIFEST_TMP"
            return 1
        fi

        # 2. Write immutable frame_<id>.png on cache filesystem
        mkdir -p "$CACHE_DIR" 2>/dev/null || true
        FRAME_TARGET="$CACHE_DIR/frame_${FRAME_ID}.png"
        FRAME_CACHE_TMP="$CACHE_DIR/.frame_${FRAME_ID}.png.tmp"
        if ! cp -f "$FRAME_TMP" "$FRAME_CACHE_TMP" 2>/dev/null || [ ! -s "$FRAME_CACHE_TMP" ] || ! mv -f "$FRAME_CACHE_TMP" "$FRAME_TARGET" 2>/dev/null; then
            log "Failed committing frame image for $FRAME_ID; marking desync for retry"
            mkdir -p "$WORK_DIR" 2>/dev/null || true
            touch "$DESYNC_FLAG" 2>/dev/null || true
            rm -f "$FRAME_CACHE_TMP" "$FRAME_TMP" "$MANIFEST_TMP"
            return 1
        fi

        # 3. Single atomic pointer commit via last_frame_id; roll back uncommitted frame on failure
        ID_TMP="$CACHE_DIR/.last_frame_id.tmp"
        if ! printf '%s\n' "$FRAME_ID" > "$ID_TMP" 2>/dev/null || ! mv -f "$ID_TMP" "$LAST_FRAME_FILE" 2>/dev/null; then
            log "Failed persisting last_frame_id for $FRAME_ID; rolling back and marking desync"
            if [ "$FRAME_ID" != "$LAST_ID" ]; then
                rm -f "$FRAME_TARGET" 2>/dev/null || true
            fi
            mkdir -p "$WORK_DIR" 2>/dev/null || true
            touch "$DESYNC_FLAG" 2>/dev/null || true
            rm -f "$ID_TMP" "$FRAME_TMP" "$MANIFEST_TMP"
            return 1
        fi

        # 4. Clear desync flag and prune previous frame files
        rm -f "$DESYNC_FLAG" "$FRAME_TMP" "$MANIFEST_TMP"
        for OLD_F in "$CACHE_DIR"/frame_*.png; do
            [ -e "$OLD_F" ] || continue
            [ "$OLD_F" = "$FRAME_TARGET" ] || rm -f "$OLD_F" 2>/dev/null || true
        done
        rm -f "$CACHE_IMG" 2>/dev/null || true

        log "Displayed frame=$FRAME_ID (poll=${ACTIVE_POLL_SECONDS}s night=$ACTIVE_NIGHT_PAUSED)"
        return 0
    done

    log "Server unreachable or auth rejected; preserving last cached frame"
    if [ -n "${EXIT_FLAG:-}" ] && [ -f "$EXIT_FLAG" ]; then
        return 1
    fi
    if [ "$FORCE_RENDER" = "1" ] && get_cached_image_path >/dev/null 2>&1; then
        render_cached_frame || true
    fi
    return 1
}

compute_battery_sleep_seconds() {
    BASE_SLEEP="${BATTERY_DEFAULT_SLEEP:-3600}"
    if ! [ "$BASE_SLEEP" -ge 300 ] 2>/dev/null; then
        BASE_SLEEP=3600
    fi
    if [ "$BASE_SLEEP" -gt 43200 ] 2>/dev/null; then
        BASE_SLEEP=43200
    fi

    if [ "${ACTIVE_NIGHT_PAUSED:-false}" = "true" ] && [ -n "${ACTIVE_POLL_SECONDS:-}" ] && [ "$ACTIVE_POLL_SECONDS" -ge 60 ] 2>/dev/null; then
        NIGHT_SLEEP="$ACTIVE_POLL_SECONDS"
        if [ "$NIGHT_SLEEP" -gt 43200 ] 2>/dev/null; then
            NIGHT_SLEEP=43200
        fi
        printf '%s\n' "$NIGHT_SLEEP"
        return 0
    fi

    printf '%s\n' "$BASE_SLEEP"
}
