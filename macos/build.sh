#!/bin/bash
# Builds YTracklist.app in the project folder. Needs Python 3.10+ and Apple's
# command line tools (xcode-select --install).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD; B=$ROOT/build; APP=$B/YTracklist.app
mkdir -p "$B"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -c 'import PyInstaller, ytmusicapi' 2>/dev/null ||
  .venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt pyinstaller

trap 'kill $(jobs -p) 2>/dev/null || true' EXIT  # if one part fails, stop the others
# The three parts are independent, so build them side by side.
.venv/bin/python -m PyInstaller --noconfirm --log-level WARN --onedir --name server \
  --add-data "$ROOT/static:static" --collect-data ytmusicapi \
  --distpath "$B/dist" --workpath "$B/work" --specpath "$B" app.py & server=$!
clang -O2 -fobjc-arc -Wall -mmacosx-version-min=14.5 -framework Cocoa -framework WebKit macos/main.m -o "$B/YTracklist" & window=$!
( set -e
  clang -fobjc-arc -framework Cocoa macos/icon.m -o "$B/icon"
  "$B/icon" "$B/icon.png"
  mkdir -p "$B/AppIcon.iconset"
  for s in 16 32 128 256 512; do
    sips -z $s $s "$B/icon.png" --out "$B/AppIcon.iconset/icon_${s}x${s}.png" >/dev/null
    sips -z $((s*2)) $((s*2)) "$B/icon.png" --out "$B/AppIcon.iconset/icon_${s}x${s}@2x.png" >/dev/null
  done
  iconutil -c icns "$B/AppIcon.iconset" -o "$B/AppIcon.icns" ) & icon=$!
wait $server; wait $window; wait $icon

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp macos/Info.plist "$APP/Contents/"
cp "$B/YTracklist" "$APP/Contents/MacOS/"
cp "$B/AppIcon.icns" "$APP/Contents/Resources/"
cp -R "$B/dist/server" "$APP/Contents/Resources/server"
codesign --force --deep --sign - "$APP"
rm -rf "$ROOT/YTracklist.app"
mv "$APP" "$ROOT/YTracklist.app"
echo "Built $ROOT/YTracklist.app"
