#!/bin/sh
# Launcher invoked by KUAL; copies runtime files to /var/tmp and launches background worker

EXT_DIR="/mnt/us/extensions/inkdesk"
WORK_DIR="/var/tmp/inkdesk"
PID_FILE="$WORK_DIR/worker.pid"
MODE="${1:-plugged}"

mkdir -p "$WORK_DIR"
cp -f "$EXT_DIR/config.sh" "$WORK_DIR/config.sh"
cp -f "$EXT_DIR/bin/common.sh" "$WORK_DIR/common.sh"
cp -f "$EXT_DIR/bin/worker.sh" "$WORK_DIR/worker.sh"
chmod 755 "$WORK_DIR/config.sh" "$WORK_DIR/common.sh" "$WORK_DIR/worker.sh"

# Idempotent singleton guard: terminate any existing worker cleanly without restarting GUI
NO_RESTORE_FLAG="$WORK_DIR/no_restore"
kill_pid_file() {
    F="$1"
    [ -f "$F" ] || return 0
    while read -r P; do
        [ -n "$P" ] && kill "$P" 2>/dev/null || true
    done < "$F"
}

if [ -f "$PID_FILE" ]; then
    OLD_PID=$(cat "$PID_FILE" 2>/dev/null)
    touch "$NO_RESTORE_FLAG" 2>/dev/null || true
    if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
        kill "$OLD_PID" 2>/dev/null || true
        sleep 1
        kill -0 "$OLD_PID" 2>/dev/null && kill -9 "$OLD_PID" 2>/dev/null || true
    fi
fi
kill_pid_file "$WORK_DIR/active_child.pid"
kill_pid_file "$WORK_DIR/lipc.pid"
kill_pid_file "$WORK_DIR/watcher.pids"
rm -f "$PID_FILE" "$NO_RESTORE_FLAG" "$WORK_DIR/exit_requested" "$WORK_DIR/active_child.pid" "$WORK_DIR/lipc.pid" "$WORK_DIR/watcher.pids"
rm -rf "$WORK_DIR/restore.lock"

nohup /bin/sh "$WORK_DIR/worker.sh" "$MODE" >/dev/null 2>&1 &
exit 0
