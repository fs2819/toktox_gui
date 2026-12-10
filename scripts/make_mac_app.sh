#!/bin/bash
# Build dist/toktox.app: a double-clickable launcher for this checkout's venv.
# Drag it to /Applications (or ~/Applications) afterwards. It opens the viewer with no file;
# use Browse… to pick one. Rebuild it if this checkout moves.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$ROOT/dist/toktox.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS"
cat > "$APP/Contents/MacOS/toktox" <<SH
#!/bin/bash
exec "$ROOT/.venv/bin/toktox-gui" "\$@"
SH
chmod +x "$APP/Contents/MacOS/toktox"
# Icon: toktox_gui/assets/icon.png (scripts/make_icon.py) at the sizes iconutil wants
mkdir -p "$APP/Contents/Resources" "$ROOT/dist/toktox.iconset"
for n in 16 32 128 256 512; do
  sips -z $n $n "$ROOT/toktox_gui/assets/icon.png" --out "$ROOT/dist/toktox.iconset/icon_${n}x${n}.png" >/dev/null
  sips -z $((2 * n)) $((2 * n)) "$ROOT/toktox_gui/assets/icon.png" --out "$ROOT/dist/toktox.iconset/icon_${n}x${n}@2x.png" >/dev/null
done
iconutil -c icns "$ROOT/dist/toktox.iconset" -o "$APP/Contents/Resources/toktox.icns"
rm -rf "$ROOT/dist/toktox.iconset"
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>toktox</string>
  <key>CFBundleIdentifier</key><string>net.fsheehan.toktox-gui</string>
  <key>CFBundleExecutable</key><string>toktox</string>
  <key>CFBundleIconFile</key><string>toktox</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
echo "built $APP"
