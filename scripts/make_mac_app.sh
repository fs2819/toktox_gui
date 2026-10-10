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
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>toktox</string>
  <key>CFBundleIdentifier</key><string>net.fsheehan.toktox-gui</string>
  <key>CFBundleExecutable</key><string>toktox</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.1.0</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
echo "built $APP"
