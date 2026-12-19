#!/bin/sh
# Background worker for InkDesk Kindle client (runs from /var/tmp/inkdesk)

WORK_DIR="${WORK_DIR:-/var/tmp/inkdesk}"
MODE="${1:-plugged}"
WORKER_PID=$$
GUI_STOP_DELAY="${GUI_STOP_DELAY:-2}"
BATTERY_SETTLE_DELAY="${BATTERY_SETTLE_DELAY:-1}"
SCREENSAVER_REPAINT_DELAY="${SCREENSAVER_REPAINT_DELAY:-1}"

EXIT_FLAG="$WORK_DIR/exit_requested"
NO_RESTORE_FLAG="$WORK_DIR/no_restore"
RESTORE_LOCK="$WORK_DIR/restore.lock"
WATCHER_PIDS_FILE="$WORK_DIR/watcher.pids"
LIPC_PID_FILE="$WORK_DIR/lipc.pid"
ACTIVE_CHILD_PID_FILE="$WORK_DIR/active_child.pid"
BLANKET_STATE_FILE="$WORK_DIR/blanket_unloaded"
export EXIT_FLAG ACTIVE_CHILD_PID_FILE

. "$WORK_DIR/config.sh"
. "$WORK_DIR/common.sh"

setup_env
rm -rf "$RESTORE_LOCK" 2>/dev/null || true
rm -f "$EXIT_FLAG" "$NO_RESTORE_FLAG" "$WATCHER_PIDS_FILE" "$LIPC_PID_FILE" "$ACTIVE_CHILD_PID_FILE" "$BLANKET_STATE_FILE" "$WORK_DIR"/ev_*.bin "$WORK_DIR/lipc_plugged.evt" 2>/dev/null || true
echo "$WORKER_PID" > "$PID_FILE"
log "Starting InkDesk worker in mode=$MODE (pid=$WORKER_PID)"

# Prevent SIGTERM/SIGHUP from Upstart GUI stop from killing us
trap "" TERM HUP
stop lab126_gui >/dev/null 2>&1 || true
sleep "$GUI_STOP_DELAY"
trap - TERM HUP

set_prevent_screensaver() {
    VAL="$1"
    lipc-set-prop -i com.lab126.powerd preventScreenSaver "$VAL" 2>/dev/null \
        || lipc-set-prop com.lab126.powerd preventScreenSaver "$VAL" 2>/dev/null \
        || true
}

disable_blanket_screensaver() {
    if [ ! -f "$BLANKET_STATE_FILE" ]; then
        BLANKET_ORIG=$(lipc-get-prop com.lab126.blanket load 2>/dev/null || true)
        printf '%s\n' "$BLANKET_ORIG" > "$BLANKET_STATE_FILE" 2>/dev/null || true
    fi
    for MOD in screensaver ad_screensaver splash; do
        lipc-set-prop -s com.lab126.blanket unload "$MOD" 2>/dev/null \
            || lipc-set-prop com.lab126.blanket unload "$MOD" 2>/dev/null \
            || true
    done
}

restore_blanket_screensaver() {
    [ -f "$BLANKET_STATE_FILE" ] || return 0
    BLANKET_ORIG=$(cat "$BLANKET_STATE_FILE" 2>/dev/null || true)
    rm -f "$BLANKET_STATE_FILE" 2>/dev/null || true
    RESTORED_ANY=0
    case "$BLANKET_ORIG" in
        *ad_screensaver*)
            lipc-set-prop -s com.lab126.blanket load ad_screensaver 2>/dev/null \
                || lipc-set-prop com.lab126.blanket load ad_screensaver 2>/dev/null \
                || true
            RESTORED_ANY=1
            ;;
    esac
    case "$BLANKET_ORIG" in
        *screensaver*)
            lipc-set-prop -s com.lab126.blanket load screensaver 2>/dev/null \
                || lipc-set-prop com.lab126.blanket load screensaver 2>/dev/null \
                || true
            RESTORED_ANY=1
            ;;
    esac
    if [ "$RESTORED_ANY" = "0" ]; then
        lipc-set-prop -s com.lab126.blanket load screensaver 2>/dev/null \
            || lipc-set-prop com.lab126.blanket load screensaver 2>/dev/null \
            || true
    fi
}

register_watcher_pid() {
    [ -n "${1:-}" ] && printf '%s\n' "$1" >> "$WATCHER_PIDS_FILE" 2>/dev/null || true
}

kill_pid_from_file() {
    F="$1"
    [ -f "$F" ] || return 0
    while read -r P; do
        [ -n "$P" ] && [ "$P" != "$WORKER_PID" ] || continue
        kill "$P" 2>/dev/null || true
    done < "$F"
}

cleanup_children() {
    kill_pid_from_file "$ACTIVE_CHILD_PID_FILE"
    kill_pid_from_file "$LIPC_PID_FILE"
    kill_pid_from_file "$WATCHER_PIDS_FILE"
    rm -f "$ACTIVE_CHILD_PID_FILE" "$LIPC_PID_FILE" "$WATCHER_PIDS_FILE" "$WORK_DIR"/ev_*.bin "$WORK_DIR/lipc_plugged.evt" 2>/dev/null || true
}

trigger_exit() {
    REASON="$1"
    if [ ! -f "$EXIT_FLAG" ]; then
        printf '%s\n' "$REASON" > "$EXIT_FLAG" 2>/dev/null || true
    fi
    kill_pid_from_file "$ACTIVE_CHILD_PID_FILE"
    kill_pid_from_file "$LIPC_PID_FILE"
    kill -USR1 "$WORKER_PID" 2>/dev/null || true
}

sleep_interruptible() {
    TOTAL="$1"
    ELAPSED=0
    while [ "$ELAPSED" -lt "$TOTAL" ]; do
        [ -f "$EXIT_FLAG" ] && return 0
        sleep 1
        ELAPSED=$((ELAPSED + 1))
    done
}

restore_kindle() {
    mkdir "$RESTORE_LOCK" 2>/dev/null || exit 0
    trap "" USR1 INT TERM HUP

    if [ -f "$NO_RESTORE_FLAG" ]; then
        log "Worker replaced/stopped without UI restore"
        cleanup_children
        restore_blanket_screensaver
        rm -f "$PID_FILE" "$NO_RESTORE_FLAG" "$EXIT_FLAG" 2>/dev/null || true
        exit 0
    fi

    REASON="normal"
    if [ -s "$EXIT_FLAG" ]; then
        REASON=$(head -n 1 "$EXIT_FLAG" 2>/dev/null || echo "normal")
    fi
    log "Exit triggered ($REASON); restoring Kindle UI..."

    cleanup_children

    lipc-set-prop -i com.lab126.powerd deferSuspend 60 2>/dev/null || true

    if [ -x "$FBINK" ]; then
        "$FBINK" -q -c -f -m -y 10 "Restoring Kindle UI..." 2>/dev/null || true
    fi

    restore_blanket_screensaver
    set_prevent_screensaver 0

    PWR_STATE=$(lipc-get-prop com.lab126.powerd state 2>/dev/null || true)
    case "$PWR_STATE" in
        *screenSaver*|*ScreenSaver*|*suspend*|*Suspend*)
            lipc-set-prop -i com.lab126.powerd powerButton 1 2>/dev/null \
                || powerd_test -p >/dev/null 2>&1 \
                || true
            ;;
    esac

    rm -f "$PID_FILE" "$EXIT_FLAG" 2>/dev/null || true

    GUI_RC=0
    (cd / && start lab126_gui >/dev/null 2>&1) || GUI_RC=$?
    log "Kindle UI restore requested (powerd_state=${PWR_STATE:-unknown} start_gui_rc=$GUI_RC)"
    exit 0
}

watch_power_device() {
    DEV="$1"
    EV_SIZE=$(detect_input_event_size)
    DEV_BASE=$(basename "$DEV")
    EV_TMP="$WORK_DIR/ev_pwr_${DEV_BASE}.bin"
    DD_PID=""

    trap '[ -n "$DD_PID" ] && kill "$DD_PID" 2>/dev/null || true; rm -f "$EV_TMP"; exit 0' USR1 INT TERM HUP

    exec 3< "$DEV" 2>/dev/null || exit 0
    while [ ! -f "$EXIT_FLAG" ]; do
        dd bs="$EV_SIZE" count=1 <&3 > "$EV_TMP" 2>/dev/null &
        DD_PID=$!
        wait "$DD_PID" 2>/dev/null || break
        DD_PID=""
        [ -s "$EV_TMP" ] || break
        HEX=$(bytes_to_hex < "$EV_TMP") || break
        case "$HEX" in
            *0100740001000000|*0100740000000000|*01008e0001000000|*01008f0001000000|*0100cd0001000000|*0100660001000000)
                trigger_exit "power_key:$DEV"
                break
                ;;
        esac
    done
    exec 3<&- 2>/dev/null || true
    rm -f "$EV_TMP" 2>/dev/null || true
}

watch_touch_device() {
    DEV="$1"
    EV_SIZE=$(detect_input_event_size)
    DEV_BASE=$(basename "$DEV")
    EV_TMP="$WORK_DIR/ev_touch_${DEV_BASE}.bin"
    REQ_TAPS="${TOUCH_EXIT_TAPS:-3}"
    TOUCH_ACTIVE=0
    TAP_COUNT=0
    FIRST_TAP_TS=0
    DD_PID=""

    trap '[ -n "$DD_PID" ] && kill "$DD_PID" 2>/dev/null || true; rm -f "$EV_TMP"; exit 0' USR1 INT TERM HUP

    exec 3< "$DEV" 2>/dev/null || exit 0
    while [ ! -f "$EXIT_FLAG" ]; do
        dd bs="$EV_SIZE" count=1 <&3 > "$EV_TMP" 2>/dev/null &
        DD_PID=$!
        wait "$DD_PID" 2>/dev/null || break
        DD_PID=""
        [ -s "$EV_TMP" ] || break
        HEX=$(bytes_to_hex < "$EV_TMP") || break
        IS_DOWN=0
        IS_UP=0
        case "$HEX" in
            *01004a0101000000)
                IS_DOWN=1
                ;;
            *01004a0100000000|*03003900ffffffff)
                IS_UP=1
                ;;
            *03003900*)
                IS_DOWN=1
                ;;
        esac
        if [ "$IS_DOWN" = "1" ]; then
            if [ "$TOUCH_ACTIVE" = "0" ]; then
                TOUCH_ACTIVE=1
                NOW=$(date +%s)
                if [ $((NOW - FIRST_TAP_TS)) -gt 5 ]; then
                    TAP_COUNT=1
                    FIRST_TAP_TS="$NOW"
                else
                    TAP_COUNT=$((TAP_COUNT + 1))
                fi
                if [ "$TAP_COUNT" -ge "$REQ_TAPS" ]; then
                    trigger_exit "touch_taps:$DEV"
                    break
                fi
            fi
        elif [ "$IS_UP" = "1" ]; then
            TOUCH_ACTIVE=0
        fi
    done
    exec 3<&- 2>/dev/null || true
    rm -f "$EV_TMP" 2>/dev/null || true
}

watch_lipc_plugged() {
    EVT_TMP="$WORK_DIR/lipc_plugged.evt"
    LP_PID=""
    SLEEP_PID=""

    trap '[ -n "$LP_PID" ] && kill "$LP_PID" 2>/dev/null || true; [ -n "$SLEEP_PID" ] && kill "$SLEEP_PID" 2>/dev/null || true; rm -f "$EVT_TMP"; exit 0' USR1 INT TERM HUP

    while [ ! -f "$EXIT_FLAG" ]; do
        rm -f "$EVT_TMP" 2>/dev/null || true
        lipc-wait-event -s 300 com.lab126.powerd goingToScreenSaver,outOfScreenSaver,exitingScreenSaver,resuming > "$EVT_TMP" 2>/dev/null &
        LP_PID=$!
        wait "$LP_PID" 2>/dev/null || true
        LP_PID=""
        if [ -s "$EVT_TMP" ]; then
            EVT=$(cat "$EVT_TMP" 2>/dev/null || true)
            case "$EVT" in
                *goingToScreenSaver*|*outOfScreenSaver*|*exitingScreenSaver*|*resuming*)
                    trigger_exit "lipc:$EVT"
                    break
                    ;;
            esac
        fi
        [ -f "$EXIT_FLAG" ] && break
        sleep 1 &
        SLEEP_PID=$!
        wait "$SLEEP_PID" 2>/dev/null || true
        SLEEP_PID=""
    done
    rm -f "$EVT_TMP" 2>/dev/null || true
}

start_exit_watchers() {
    W_MODE="$1"
    TOUCH_DEVS_ALL=$(detect_touch_input_devices)
    POWER_DEVS=$(detect_power_input_devices)
    if [ -z "$POWER_DEVS" ]; then
        for DEV in "$INPUT_DEV_DIR"/event*; do
            [ -e "$DEV" ] && [ -r "$DEV" ] || continue
            if [ "$W_MODE" = "battery" ]; then
                IS_TOUCH=0
                for TDEV in $TOUCH_DEVS_ALL; do
                    if [ "$DEV" = "$TDEV" ]; then
                        IS_TOUCH=1
                        break
                    fi
                done
                [ "$IS_TOUCH" = "1" ] && continue
            fi
            if [ -z "$POWER_DEVS" ]; then
                POWER_DEVS="$DEV"
            else
                POWER_DEVS="$POWER_DEVS $DEV"
            fi
        done
    fi

    for DEV in $POWER_DEVS; do
        watch_power_device "$DEV" &
        register_watcher_pid "$!"
    done

    TOUCH_DEVS=""
    if [ "$W_MODE" = "plugged" ]; then
        watch_lipc_plugged &
        register_watcher_pid "$!"

        REQ_TAPS="${TOUCH_EXIT_TAPS:-3}"
        if [ "$REQ_TAPS" -gt 0 ] 2>/dev/null; then
            TOUCH_DEVS="$TOUCH_DEVS_ALL"
            for DEV in $TOUCH_DEVS; do
                watch_touch_device "$DEV" &
                register_watcher_pid "$!"
            done
        fi
    fi

    log "Exit watchers armed (mode=$W_MODE power_devs='$POWER_DEVS' touch_devs='$TOUCH_DEVS')"
}

trap 'restore_kindle' USR1 INT TERM HUP

if [ "$MODE" = "battery" ]; then
    log "Battery RTC mode active"
    start_exit_watchers "battery"
    disable_blanket_screensaver
    log "Unloaded blanket screensaver overlays"

    ensure_wifi || true
    if [ ! -f "$EXIT_FLAG" ] && ! sync_once 1; then
        if [ ! -f "$EXIT_FLAG" ] && ! get_cached_image_path >/dev/null 2>&1 && [ -x "$FBINK" ]; then
            "$FBINK" -q -c -f -m -y 5 "InkDesk: Cannot reach Mac server" 2>/dev/null || true
        fi
    fi

    [ -f "$EXIT_FLAG" ] && restore_kindle
    set_prevent_screensaver 0

    (
        trap 'exit 0' USR1 INT TERM HUP
        sleep "$BATTERY_SETTLE_DELAY"
        [ -f "$EXIT_FLAG" ] || powerd_test -p >/dev/null 2>&1 || true
    ) &
    register_watcher_pid "$!"

    (
        trap 'exit 0' USR1 INT TERM HUP
        {
            lipc-wait-event -m com.lab126.powerd goingToScreenSaver,readyToSuspend,wakeupFromSuspend,outOfScreenSaver,exitingScreenSaver 2>/dev/null &
            echo "$!" > "$LIPC_PID_FILE" 2>/dev/null || true
            wait "$!" 2>/dev/null || true
        } | while read -r EVENT; do
            [ -f "$EXIT_FLAG" ] && break
            case "$EVENT" in
                goingToScreenSaver*)
                    lipc-set-prop -i com.lab126.powerd deferSuspend 10 2>/dev/null || true
                    disable_blanket_screensaver
                    sleep_interruptible "$SCREENSAVER_REPAINT_DELAY"
                    if [ ! -f "$EXIT_FLAG" ] && get_cached_image_path >/dev/null 2>&1; then
                        render_cached_frame || true
                    fi
                    log "Entered screensaver; kept InkDesk artwork on display"
                    lipc-set-prop -i com.lab126.powerd deferSuspend 0 2>/dev/null || true
                    ;;
                readyToSuspend*)
                    SLEEP_SEC=$(compute_battery_sleep_seconds)
                    lipc-set-prop -i com.lab126.powerd rtcWakeup "$SLEEP_SEC" 2>/dev/null || true
                    log "Scheduled RTC wakeup in ${SLEEP_SEC}s (night=${ACTIVE_NIGHT_PAUSED:-false})"
                    ;;
                wakeupFromSuspend*)
                    lipc-set-prop -i com.lab126.powerd deferSuspend 60 2>/dev/null || true
                    log "Woke from suspend; checking manifest..."
                    ensure_wifi || true
                    if [ ! -f "$EXIT_FLAG" ]; then
                        sync_once 0 || true
                    fi
                    lipc-set-prop -i com.lab126.powerd deferSuspend 0 2>/dev/null || true
                    ;;
                outOfScreenSaver*|exitingScreenSaver*)
                    trigger_exit "lipc:$EVENT"
                    break
                    ;;
            esac
        done
    ) &
    LIPC_LOOP_PID=$!
    register_watcher_pid "$LIPC_LOOP_PID"
    [ -f "$EXIT_FLAG" ] || wait "$LIPC_LOOP_PID" 2>/dev/null || true

    restore_kindle
else
    set_prevent_screensaver 1
    start_exit_watchers "plugged"
    FIRST_RUN=1

    while [ ! -f "$EXIT_FLAG" ]; do
        ensure_wifi || true
        [ -f "$EXIT_FLAG" ] && break
        if ! sync_once "$FIRST_RUN"; then
            if [ ! -f "$EXIT_FLAG" ] && [ "$FIRST_RUN" = "1" ] && ! get_cached_image_path >/dev/null 2>&1 && [ -x "$FBINK" ]; then
                "$FBINK" -q -c -f -m -y 5 "InkDesk: Cannot reach Mac server" 2>/dev/null || true
            fi
        fi
        [ -f "$EXIT_FLAG" ] && break
        FIRST_RUN=0

        WAIT_SEC=${ACTIVE_POLL_SECONDS:-${FALLBACK_POLL_SECONDS:-300}}
        sleep_interruptible "$WAIT_SEC"
    done

    restore_kindle
fi
