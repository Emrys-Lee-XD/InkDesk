#!/bin/sh
set -eu

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
KINDLE_ROOT="${1:-/Volumes/Kindle}"

if [ -L "$KINDLE_ROOT" ] || [ ! -d "$KINDLE_ROOT" ]; then
    echo "Error: Kindle root directory does not exist or is a symlink: $KINDLE_ROOT" >&2
    exit 1
fi

EXT_ROOT="$KINDLE_ROOT/extensions"
if [ -L "$EXT_ROOT" ] || [ ! -d "$EXT_ROOT" ]; then
    echo "Error: Expected real extensions directory at $EXT_ROOT" >&2
    exit 1
fi

# Require at least one Kindle root marker so unrelated directories are rejected
if [ ! -d "$KINDLE_ROOT/documents" ] && [ ! -d "$KINDLE_ROOT/system" ] && [ ! -f "$EXT_ROOT/KUAL.cfg" ]; then
    echo "Error: $KINDLE_ROOT does not look like a mounted Kindle root" >&2
    exit 1
fi

TARGET_DIR="$EXT_ROOT/inkdesk"
if [ -L "$TARGET_DIR" ]; then
    echo "Error: Refusing to replace symlink at $TARGET_DIR" >&2
    exit 1
fi

if [ -d "$TARGET_DIR" ]; then
    if [ ! -f "$TARGET_DIR/config.xml" ] || ! grep -q "InkDesk" "$TARGET_DIR/config.xml" 2>/dev/null || [ ! -f "$TARGET_DIR/bin/common.sh" ]; then
        echo "Error: Existing $TARGET_DIR does not belong to InkDesk; aborting" >&2
        exit 1
    fi
fi

STAGING_DIR="$EXT_ROOT/.inkdesk.staging.$$"
BACKUP_DIR="$EXT_ROOT/.inkdesk.backup.$$"
cleanup() {
    rm -rf "$STAGING_DIR"
}
trap cleanup EXIT INT TERM

rm -rf "$STAGING_DIR" "$BACKUP_DIR"
COPYFILE_DISABLE=1 cp -R "$PROJECT_DIR/kindle/inkdesk" "$STAGING_DIR"

# Preserve existing cache & log on upgrades
if [ -d "$TARGET_DIR/cache" ]; then
    COPYFILE_DISABLE=1 cp -R "$TARGET_DIR/cache" "$STAGING_DIR/cache"
fi
if [ -f "$TARGET_DIR/inkdesk.log" ]; then
    COPYFILE_DISABLE=1 cp -f "$TARGET_DIR/inkdesk.log" "$STAGING_DIR/inkdesk.log"
fi

# Populate SERVER_BASES and optional tokens into staged config.sh from local config
CFG_FILE="$PROJECT_DIR/config/config.json"
if [ ! -f "$CFG_FILE" ]; then
    CFG_FILE="$PROJECT_DIR/config/config.example.json"
fi

python3 - "$CFG_FILE" "$STAGING_DIR/config.sh" <<'PY'
import json
import sys
from pathlib import Path

cfg = json.load(open(sys.argv[1], encoding="utf-8"))
srv = cfg.get("server", {})
port = int(srv.get("port", 8787))
ips = srv.get("lan_ips") or ["192.168.1.100"]
bases = " ".join(f"http://{ip}:{port}" for ip in ips)
read_tok = str(srv.get("read_token") or "").replace('"', '\\"')
ctrl_tok = str(srv.get("control_token") or "").replace('"', '\\"')

cfg_sh = Path(sys.argv[2])
out = []
for line in cfg_sh.read_text(encoding="utf-8").splitlines():
    if line.startswith("SERVER_BASES="):
        out.append(f'SERVER_BASES="{bases}"')
    elif line.startswith("READ_TOKEN="):
        out.append(f'READ_TOKEN="{read_tok}"')
    elif line.startswith("CONTROL_TOKEN="):
        out.append(f'CONTROL_TOKEN="{ctrl_tok}"')
    else:
        out.append(line)
cfg_sh.write_text("\n".join(out) + "\n", encoding="utf-8")
PY

find "$STAGING_DIR" -name "._*" -delete 2>/dev/null || true

# Validate staged extension before touching any installed version
python3 -c "import xml.etree.ElementTree as ET; ET.parse('$STAGING_DIR/config.xml')"
python3 -m json.tool "$STAGING_DIR/menu.json" >/dev/null
for file in "$STAGING_DIR/config.sh" "$STAGING_DIR"/bin/*.sh; do
    sh -n "$file" || exit 1
done

# Atomic swap on same filesystem with rollback on failure
if [ -d "$TARGET_DIR" ]; then
    mv "$TARGET_DIR" "$BACKUP_DIR" || exit 1
fi

if ! mv "$STAGING_DIR" "$TARGET_DIR"; then
    if [ -d "$BACKUP_DIR" ]; then
        mv "$BACKUP_DIR" "$TARGET_DIR" 2>/dev/null || true
    fi
    echo "Error: Failed moving staged InkDesk into $TARGET_DIR; restored previous version" >&2
    exit 1
fi

rm -rf "$BACKUP_DIR"
find "$TARGET_DIR" -name "._*" -delete 2>/dev/null || true
rm -f "$EXT_ROOT/._inkdesk" 2>/dev/null || true

echo "Deployed InkDesk KUAL client to $TARGET_DIR"
