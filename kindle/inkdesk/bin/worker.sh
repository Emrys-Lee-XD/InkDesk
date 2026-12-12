#!/bin/sh
# Background worker for InkDesk Kindle client (runs from /var/tmp/inkdesk)

WORK_DIR="/var/tmp/inkdesk"
MODE="${1:-plugged}"
WORKER_PID=$$

. "$WORK_DIR/config.sh"
. "$WORK_DIR/common.sh"

setup_env
echo "$WORKER_PID" > "$PID_FILE"
log "Starting InkDesk worker in mode=$MODE (pid=$WORKER_PID)"

# Prevent SIGTERM/SIGHUP from Upstart GUI stop from killing us
trap "" TERM HUP
stop lab126_gui >/dev/null 2>&1 || true
sleep 2
trap - TERM HUP

restore_kindle() {
    log "Restoring Kindle UI..."
    if [ -x "$FBINK" ]; then
        "$FBINK" -q -c -f -m -y 10 "Restoring Kindle UI..." 2>/dev/null || true
    fi
    lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null || true
    rm -f "$PID_FILE"
    cd / && start lab126_gui >/dev/null 2>&1 || true
    killall lipc-wait-event 2>/dev/null || true
    if [ -n "${WORKER_PID:-}" ] && [ "$WORKER_PID" != "$$" ]; then
        kill "$WORKER_PID" 2>/dev/null || true
    fi
    exit 0
}

if [ "$MODE" = "battery" ]; then
    log "Battery RTC mode active"
    ensure_wifi || true
    if ! sync_once 1; then
        if ! get_cached_image_path >/dev/null 2>&1 && [ -x "$FBINK" ]; then
            "$FBINK" -q -c -f -m -y 5 "InkDesk: Cannot reach Mac server" 2>/dev/null || true
        fi
    fi

    lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null || true
    powerd_test -p >/dev/null 2>&1 || true

    lipc-wait-event -m com.lab126.powerd readyToSuspend,wakeupFromSuspend,outOfScreenSaver 2>/dev/null | while read -r EVENT; do
        case "$EVENT" in
            readyToSuspend*)
                SLEEP_SEC=${ACTIVE_POLL_SECONDS:-${BATTERY_DEFAULT_SLEEP:-3600}}
                if [ "$SLEEP_SEC" -lt 300 ] 2>/dev/null; then
                    SLEEP_SEC=300
                fi
                lipc-set-prop -i com.lab126.powerd rtcWakeup "$SLEEP_SEC" 2>/dev/null || true
                log "Scheduled RTC wakeup in ${SLEEP_SEC}s"
                ;;
            wakeupFromSuspend*)
                lipc-set-prop -i com.lab126.powerd deferSuspend 60 2>/dev/null || true
                log "Woke from suspend; checking manifest..."
                ensure_wifi || true
                sync_once 0 || true
                lipc-set-prop -i com.lab126.powerd deferSuspend 0 2>/dev/null || true
                ;;
            outOfScreenSaver*)
                log "User woke device (outOfScreenSaver); exiting"
                restore_kindle
                ;;
        esac
    done

    restore_kindle
else
    lipc-set-prop com.lab126.powerd preventScreenSaver 1 2>/dev/null || true
    FIRST_RUN=1

    while true; do
        ensure_wifi || true
        if ! sync_once "$FIRST_RUN"; then
            if [ "$FIRST_RUN" = "1" ] && ! get_cached_image_path >/dev/null 2>&1 && [ -x "$FBINK" ]; then
                "$FBINK" -q -c -f -m -y 5 "InkDesk: Cannot reach Mac server" 2>/dev/null || true
            fi
        fi
        FIRST_RUN=0

        WAIT_SEC=${ACTIVE_POLL_SECONDS:-${FALLBACK_POLL_SECONDS:-300}}
        T0=$(date +%s)
        EVT=$(lipc-wait-event -s "$WAIT_SEC" com.lab126.powerd goingToScreenSaver 2>/dev/null || true)
        case "$EVT" in
            *goingToScreenSaver*)
                log "Power button / screensaver triggered; exiting"
                restore_kindle
                ;;
        esac
        T1=$(date +%s)
        DIFF=$((T1 - T0))
        if [ "$DIFF" -lt 2 ]; then
            sleep "$WAIT_SEC"
        fi
    done
fi
