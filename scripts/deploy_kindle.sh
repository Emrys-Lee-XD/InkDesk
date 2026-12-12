#!/bin/sh
set -eu

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
TARGET_DIR="${1:-/Volumes/Kindle/extensions/inkdesk}"
KINDLE_ROOT="$(dirname "$(dirname "$TARGET_DIR")")"

if [ ! -d "$(dirname "$TARGET_DIR")" ]; then
    echo "Error: Target parent directory $(dirname "$TARGET_DIR") does not exist. Is Kindle mounted?" >&2
    exit 1
fi

rm -rf "$TARGET_DIR"
COPYFILE_DISABLE=1 cp -R "$PROJECT_DIR/kindle/inkdesk" "$TARGET_DIR"

# Populate SERVER_BASES on the Kindle from local config/config.json if present
CFG_FILE="$PROJECT_DIR/config/config.json"
if [ ! -f "$CFG_FILE" ]; then
    CFG_FILE="$PROJECT_DIR/config/config.example.json"
fi

SERVER_BASES=$(python3 -c "
import json, sys
cfg = json.load(open(sys.argv[1], encoding='utf-8'))
srv = cfg.get('server', {})
port = srv.get('port', 8787)
ips = srv.get('lan_ips') or ['192.168.1.100']
print(' '.join(f'http://{ip}:{port}' for ip in ips))
" "$CFG_FILE")

python3 -c "
from pathlib import Path
import sys
cfg_sh = Path(sys.argv[1])
bases = sys.argv[2]
lines = cfg_sh.read_text(encoding='utf-8').splitlines()
out = [f'SERVER_BASES=\"{bases}\"' if l.startswith('SERVER_BASES=') else l for l in lines]
cfg_sh.write_text('\n'.join(out) + '\n', encoding='utf-8')
" "$TARGET_DIR/config.sh" "$SERVER_BASES"

find "$KINDLE_ROOT/extensions" -name "._*" -delete 2>/dev/null || true

python3 -c "import xml.etree.ElementTree as ET; ET.parse('$TARGET_DIR/config.xml')"
python3 -m json.tool "$TARGET_DIR/menu.json" >/dev/null
sh -n "$TARGET_DIR/config.sh" "$TARGET_DIR"/bin/*.sh

echo "Deployed InkDesk KUAL client to $TARGET_DIR"
echo "Configured SERVER_BASES=$SERVER_BASES"
