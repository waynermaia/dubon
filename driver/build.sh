#!/bin/zsh
# Builds build/Dubon.driver, the virtual microphone (an AudioServerPlugIn).
# Signed ad hoc unless CODESIGN_ID is set.
set -euo pipefail
cd "$(dirname "$0")/.."
ASPL=third_party/libASPL
[[ -f $ASPL/include/aspl/Driver.hpp ]] || { echo "libASPL is missing: run 'git submodule update --init'"; exit 1; }
OUT=build/Dubon.driver
rm -rf "$OUT"; mkdir -p "$OUT/Contents/MacOS"
clang++ -std=c++17 -O2 -fPIC -bundle -arch arm64 -mmacosx-version-min=12.0 \
  -Wno-invalid-offsetof -I$ASPL/include -I$ASPL/src \
  driver/Driver.cpp $ASPL/src/*.cpp \
  -framework CoreFoundation -framework CoreAudio \
  -o "$OUT/Contents/MacOS/Dubon"
sed "s/@VERSION@/$(cat VERSION)/g" driver/Info.plist > "$OUT/Contents/Info.plist"
codesign --force --sign "${CODESIGN_ID:--}" "$OUT"
echo "built $OUT"
