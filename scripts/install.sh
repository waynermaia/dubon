#!/bin/zsh
# Installs what scripts/build.sh produced: Dubon.app and the virtual microphone driver.
# The driver goes into a system folder, so this asks for your password (sudo) and restarts
# the macOS audio service; audio on the Mac pauses for a few seconds.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ -d build/Dubon.app && -d build/Dubon.driver ]] || { echo "nothing to install: run scripts/build.sh first"; exit 1; }
DEST="${INSTALL_DIR:-/Applications}"
HAL=/Library/Audio/Plug-Ins/HAL

if pgrep -x Dubon >/dev/null; then
  echo "Quit Dubon first (menu bar icon > Quit Dubon)."; exit 1
fi
rm -rf "$DEST/Dubon.app"
cp -R build/Dubon.app "$DEST/Dubon.app"
echo "installed $DEST/Dubon.app"

if cmp -s build/Dubon.driver/Contents/MacOS/Dubon "$HAL/Dubon.driver/Contents/MacOS/Dubon" 2>/dev/null; then
  echo "virtual microphone already up to date"
else
  echo "installing the virtual microphone (needs your password)…"
  sudo rm -rf "$HAL/Dubon.driver"
  sudo cp -R build/Dubon.driver "$HAL/Dubon.driver"
  sudo chown -R root:wheel "$HAL/Dubon.driver"
  sudo launchctl kickstart -k system/com.apple.audio.coreaudiod || sudo killall -9 coreaudiod
  echo "installed $HAL/Dubon.driver"
fi
echo "done. Open Dubon from $DEST and choose \"Dubon Microphone\" in your call app."
