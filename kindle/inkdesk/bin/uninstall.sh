#!/bin/sh
# Safely stop worker and remove only InkDesk client files

EXT_DIR="/mnt/us/extensions/inkdesk"
WORK_DIR="/var/tmp/inkdesk"
PID_FILE="$WORK_DIR/worker.pid"
FBINK="$WORK_DIR/fbink"

kill_pid_file() {
    F="$1"
    [ -f "$F" ] || return 0
    while read -r P; do
        [ -n "$P" ] && kill "$P" 2>/dev/null || true
    done < "$F"
}

if [ -f "$PID_FILE" ]; then
    OLD_PID=$(cat "$PID_FILE" 2>/dev/null)
    touch "$WORK_DIR/no_restore" 2>/dev/null || true
    if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
        kill "$OLD_PID" 2>/dev/null || true
        sleep 1
        kill -0 "$OLD_PID" 2>/dev/null && kill -9 "$OLD_PID" 2>/dev/null || true
    fi
fi
kill_pid_file "$WORK_DIR/active_child.pid"
kill_pid_file "$WORK_DIR/lipc.pid"
kill_pid_file "$WORK_DIR/watcher.pids"

lipc-set-prop com.lab126.powerd preventScreenSaver 0 2>/dev/null || true
if [ -f "$WORK_DIR/blanket_unloaded" ]; then
    lipc-set-prop -s com.lab126.blanket load screensaver 2>/dev/null \
        || lipc-set-prop com.lab126.blanket load screensaver 2>/dev/null \
        || true
fi

if [ -x "$FBINK" ]; then
    "$FBINK" -q -c -f -m -y 5 "InkDesk uninstalled. Please reopen KUAL." 2>/dev/null || true
fi

rm -rf "$WORK_DIR" "$EXT_DIR"
exit 0
