#!/bin/sh
# Display recent InkDesk client logs on screen

EXT_DIR="/mnt/us/extensions/inkdesk"
. "$EXT_DIR/config.sh"
. "$EXT_DIR/bin/common.sh"

setup_env
if [ ! -x "$FBINK" ]; then
    exit 1
fi

if [ -s "$LOG_FILE" ]; then
    LOG_TEXT=$(tail -n 25 "$LOG_FILE")
    "$FBINK" -q -c -f -y 2 "$LOG_TEXT"
else
    "$FBINK" -q -c -f -m -y 5 "InkDesk: No log yet"
fi
