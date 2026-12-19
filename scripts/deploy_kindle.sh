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

# Bundle macOS CA certificates for HTTPS endpoints on older Kindle firmware
if [ -r "/etc/ssl/cert.pem" ]; then
    mkdir -p "$STAGING_DIR/certs"
    COPYFILE_DISABLE=1 cp -f "/etc/ssl/cert.pem" "$STAGING_DIR/certs/cacert.pem"
fi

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

EXISTING_CFG=""
if [ -f "$TARGET_DIR/config.sh" ]; then
    EXISTING_CFG="$TARGET_DIR/config.sh"
fi

python3 - "$CFG_FILE" "$STAGING_DIR/config.sh" "$EXISTING_CFG" <<'PY'
import json
import re
import shlex
import sys
from pathlib import Path

cfg = json.load(open(sys.argv[1], encoding="utf-8"))
srv = cfg.get("server", {})
port = int(srv.get("port", 8787))
public_urls = [str(u).strip().rstrip("/") for u in (srv.get("public_urls") or []) if str(u).strip()]
ips = srv.get("lan_ips") or ["192.168.1.100"]
lan_bases = [
    str(ip).strip().rstrip("/") if str(ip).strip().startswith(("http://", "https://"))
    else f"http://{str(ip).strip()}:{port}"
    for ip in ips
    if str(ip).strip()
]
bases = " ".join(dict.fromkeys(public_urls + lan_bases))
read_tok = str(srv.get("read_token") or "")
ctrl_tok = str(srv.get("control_token") or "")

host_managed = {
    "SERVER_BASES": bases,
    "READ_TOKEN": read_tok,
    "CONTROL_TOKEN": ctrl_tok,
}

device_overrides: dict[str, str] = {}
extra_lines: list[str] = []
assign_re = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")

cfg_sh = Path(sys.argv[2])
template_lines = cfg_sh.read_text(encoding="utf-8").splitlines()
template_keys = set()
for line in template_lines:
    m = assign_re.match(line.strip())
    if m:
        template_keys.add(m.group(1))

existing_path = sys.argv[3]
if existing_path and Path(existing_path).is_file():
    for raw_line in Path(existing_path).read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = assign_re.match(stripped)
        if not m:
            continue
        key = m.group(1)
        if key in host_managed:
            continue
        if key in template_keys:
            device_overrides[key] = raw_line
        else:
            extra_lines.append(raw_line)

out: list[str] = []
for line in template_lines:
    m = assign_re.match(line.strip())
    if m:
        key = m.group(1)
        if key in host_managed:
            out.append(f"{key}={shlex.quote(host_managed[key])}")
            continue
        if key in device_overrides:
            out.append(device_overrides[key])
            continue
    out.append(line)

if extra_lines:
    out.append("")
    out.append("# Preserved custom device settings")
    out.extend(extra_lines)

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
