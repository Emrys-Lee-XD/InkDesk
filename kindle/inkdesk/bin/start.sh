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

# Idempotent singleton guard: terminate any existing worker cleanly
if [ -f "$PID_FILE" ]; then
    OLD_PID=$(cat "$PID_FILE" 2>/dev/null)
    if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
        kill "$OLD_PID" 2>/dev/null || true
        sleep 1
    fi
    rm -f "$PID_FILE"
fi

nohup /bin/sh "$WORK_DIR/worker.sh" "$MODE" >/dev/null 2>&1 &
exit 0
