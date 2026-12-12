#!/bin/sh
# Safely stop worker and remove only InkDesk client files

EXT_DIR="/mnt/us/extensions/inkdesk"
WORK_DIR="/var/tmp/inkdesk"
PID_FILE="$WORK_DIR/worker.pid"
FBINK="$WORK_DIR/fbink"

if [ -f "$PID_FILE" ]; then
    OLD_PID=$(cat "$PID_FILE" 2>/dev/null)
    if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
        kill "$OLD_PID" 2>/dev/null || true
        sleep 1
    fi
fi

lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null || true

if [ -x "$FBINK" ]; then
    "$FBINK" -q -c -f -m -y 5 "InkDesk uninstalled. Please reopen KUAL." 2>/dev/null || true
fi

rm -rf "$WORK_DIR" "$EXT_DIR"
exit 0
