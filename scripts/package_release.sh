#!/bin/sh
set -eu

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${1:-v0.1.0}"
DIST_DIR="$PROJECT_DIR/dist"

mkdir -p "$DIST_DIR"

# Validate Kindle extension and host scripts per file before packaging
python3 -c "import xml.etree.ElementTree as ET; ET.parse('$PROJECT_DIR/kindle/inkdesk/config.xml')"
python3 -m json.tool "$PROJECT_DIR/kindle/inkdesk/menu.json" >/dev/null
for file in \
    "$PROJECT_DIR/kindle/inkdesk/config.sh" \
    "$PROJECT_DIR/kindle/inkdesk"/bin/*.sh \
    "$PROJECT_DIR/scripts/deploy_kindle.sh" \
    "$PROJECT_DIR/scripts/package_release.sh"
do
    sh -n "$file" || exit 1
done

for file in "$PROJECT_DIR/scripts/install_launchd.sh" "$PROJECT_DIR/scripts/uninstall_launchd.sh"; do
    bash -n "$file" || exit 1
done

KUAL_ZIP="$DIST_DIR/InkDesk-${VERSION}-kindle-kual.zip"
rm -f "$KUAL_ZIP"
(
    cd "$PROJECT_DIR/kindle"
    COPYFILE_DISABLE=1 zip -r -X "$KUAL_ZIP" inkdesk -x "*/.DS_Store" "*/._*" "inkdesk/cache/*" "inkdesk/*.log"
)

if git -C "$PROJECT_DIR" rev-parse --verify HEAD >/dev/null 2>&1; then
    SRC_TAR="$DIST_DIR/InkDesk-${VERSION}-source.tar.gz"
    git -C "$PROJECT_DIR" archive --format=tar.gz --prefix="InkDesk-${VERSION}/" -o "$SRC_TAR" HEAD
    echo "Created $SRC_TAR"
fi

echo "Created $KUAL_ZIP"
