#!/bin/zsh
# Builds build/Dubon.app (menu bar app + engine + audio helper) and build/Dubon.driver.
# Needs the Xcode Command Line Tools. Signed ad hoc unless CODESIGN_ID is set.
set -euo pipefail
cd "$(dirname "$0")/.."
VERSION=$(cat VERSION)
SIGN="${CODESIGN_ID:--}"
APP=build/Dubon.app
rm -rf "$APP"; mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

swiftc -O -swift-version 5 -o "$APP/Contents/MacOS/Dubon" app/main.swift
swiftc -O -swift-version 5 -o "$APP/Contents/Resources/dubon-audio" audio/dubon-audio.swift
cp engine/dubon_engine.py "$APP/Contents/Resources/"
sed "s/@VERSION@/$VERSION/g" app/Info.plist > "$APP/Contents/Info.plist"
cp "$APP/Contents/Resources/dubon-audio" build/dubon-audio   # for running the engine straight from the repo

codesign --force --sign "$SIGN" "$APP/Contents/Resources/dubon-audio"
codesign --force --sign "$SIGN" "$APP"
echo "built $APP ($VERSION)"

driver/build.sh
