#!/bin/zsh
# Removes Dubon.app and the virtual microphone driver. Pass --all to also delete settings,
# logs and the voice converter (including any voice models you added to it).
set -euo pipefail
DEST="${INSTALL_DIR:-/Applications}"
HAL=/Library/Audio/Plug-Ins/HAL

pkill -x Dubon 2>/dev/null || true
kill $(/usr/sbin/lsof -t -iTCP:18990 -sTCP:LISTEN) 2>/dev/null || true
pkill -x dubon-audio 2>/dev/null || true
rm -rf "$DEST/Dubon.app"
if [[ -d "$HAL/Dubon.driver" ]]; then
  echo "removing the virtual microphone (needs your password)…"
  sudo rm -rf "$HAL/Dubon.driver"
  sudo launchctl kickstart -k system/com.apple.audio.coreaudiod || sudo killall -9 coreaudiod
fi
if [[ "${1:-}" == "--all" ]]; then
  rm -rf "$HOME/Library/Application Support/Dubon" "$HOME/Library/Logs/Dubon"
  defaults delete app.dubon.Dubon 2>/dev/null || true
fi
echo "Dubon removed."
