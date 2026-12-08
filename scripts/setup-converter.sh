#!/bin/zsh
# Downloads the voice converter Dubon drives: w-okada's voice changer (MIT), the build that
# runs RVC models on a Mac. About 800 MB; on its first start the converter downloads its own
# base weights (another ~1.5 GB), so the first launch takes a few minutes.
set -euo pipefail
VERSION="v.1.5.3.17b"
URL="https://huggingface.co/wok000/vcclient000/resolve/main/MMVCServerSIO_mac_onnxcpu-nocuda_${VERSION}.zip"
DEST="${DUBON_CONVERTER_DIR:-$HOME/Library/Application Support/Dubon/converter}"

if [[ -f "$DEST/startHttp.command" ]]; then
  echo "converter already installed in $DEST"; exit 0
fi
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
echo "downloading the voice converter ${VERSION}…"
curl -L --fail --progress-bar -o "$TMP/converter.zip" "$URL"
echo "unpacking…"
ditto -x -k "$TMP/converter.zip" "$TMP/unpacked"
START=$(find "$TMP/unpacked" -name startHttp.command -maxdepth 3 | head -1)
[[ -n "$START" ]] || { echo "unexpected archive layout: startHttp.command not found"; exit 1; }
mkdir -p "$(dirname "$DEST")"
mv "$(dirname "$START")" "$DEST"
xattr -dr com.apple.quarantine "$DEST" 2>/dev/null || true
chmod +x "$DEST"/*.command

# The converter ships with a window of its own and stops when that window is closed.
# Dubon drives it over HTTP, so keep the window running but out of the Dock.
CLIENT="$DEST/MMVCServerSIO.app/Contents/MacOS/voice-changer-native-client.app"
if [[ -f "$CLIENT/Contents/Info.plist" ]]; then
  plutil -replace LSUIElement -bool true "$CLIENT/Contents/Info.plist"
  codesign --force --sign - "$CLIENT" 2>/dev/null || true
fi
echo "converter installed in $DEST"
echo "add your RVC voice models through the converter (see the README), then open Dubon."
