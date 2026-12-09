#!/bin/zsh
# Downloads the voice converter Dubon drives: w-okada's voice changer (MIT), the build that
# runs RVC models on a Mac. About 800 MB; on its first start the converter downloads its own
# base weights (another ~1.5 GB), so the first launch takes a few minutes.
set -euo pipefail
VERSION="v.1.5.3.17b"
URL="https://huggingface.co/wok000/vcclient000/resolve/main/MMVCServerSIO_mac_onnxcpu-nocuda_${VERSION}.zip"
DEST="${DUBON_CONVERTER_DIR:-$HOME/Library/Application Support/Dubon/converter}"

if [[ -f "$DEST/startHttp.command" ]]; then
  echo "converter already installed in $DEST"
else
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
  echo "converter installed in $DEST"
fi

# The converter ships with a window of its own and stops when that window program exits.
# Dubon drives it over HTTP, so swap the window for a stand-in that shows nothing. The engine
# does the same before it starts the converter; doing it here too means no window ever opens,
# and running this script again repairs an older install.
ENGINE="$(cd "$(dirname "$0")/../engine" && pwd)"
python3 - "$ENGINE" "$DEST" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import dubon_engine
print({True: "the converter will run in the background, without a window",
       False: "the converter is already set to run without a window",
       None: "warning: the converter will still open its window (see the line above)"}[dubon_engine.hide_converter_window(sys.argv[2])])
PY
echo "do not start the converter yourself: Dubon starts it when it opens."
echo "next: add a voice with scripts/add-voice.py, then open Dubon."
