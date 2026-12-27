#!/bin/bash
# Builds and signs "LLM Chat.app", which opens the chatbot in a Terminal window.
#
#   ./build_app.sh                        build the app in this folder
#   ./build_app.sh --output /Applications build it somewhere else
#   ./build_app.sh --identity "NAME"      sign with a certificate from your keychain
#                                         (list them: security find-identity -v -p codesigning)
#
# The icon comes from logo.png in this folder, ideally square and at least 1024x1024.
# The app contains a copy of chat.py, so run this again after changing it.

set -euo pipefail

APP_NAME="LLM Chat"
BUNDLE_ID="local.llm-chat"
VERSION="1.0"

SOURCE="$(cd "$(dirname "$0")" && pwd)"
LOGO="$SOURCE/logo.png"
OUTPUT="$SOURCE"
IDENTITY="-"  # "-" is an ad hoc signature: free, no certificate, for use on this Mac

fail() { echo "Error: $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
    case "$1" in
        --output)   [ $# -ge 2 ] || fail "--output needs a folder"; OUTPUT="$2"; shift 2 ;;
        --identity) [ $# -ge 2 ] || fail "--identity needs a name"; IDENTITY="$2"; shift 2 ;;
        -h|--help)  sed -n '2,11s/^# \{0,1\}//p' "$0"; exit 0 ;;
        *)          fail "unknown option $1 (see --help)" ;;
    esac
done

# ---- Check everything before building

[ -f "$LOGO" ] || fail "logo.png not found. Put your icon image at: $LOGO"
[ "$(sips -g format "$LOGO" 2>/dev/null | awk '/format:/ {print $2}')" = "png" ] || fail "logo.png isn't a valid PNG image"
for file in chat.py "$APP_NAME.command"; do
    [ -f "$SOURCE/$file" ] || fail "$file not found in $SOURCE"
done
[ -d "$OUTPUT" ] || fail "output folder doesn't exist: $OUTPUT"

DEST="$(cd "$OUTPUT" && pwd)/$APP_NAME.app"
if [ -e "$DEST" ]; then
    # Only ever replace an app that this script made
    existing="$(plutil -extract CFBundleIdentifier raw "$DEST/Contents/Info.plist" 2>/dev/null || true)"
    [ "$existing" = "$BUNDLE_ID" ] || fail "$DEST already exists and wasn't made by this script"
fi

width="$(sips -g pixelWidth "$LOGO" | awk '/pixelWidth/ {print $2}')"
height="$(sips -g pixelHeight "$LOGO" | awk '/pixelHeight/ {print $2}')"
alpha="$(sips -g hasAlpha "$LOGO" | awk '/hasAlpha/ {print $2}')"
if [ "$width" -lt 1024 ] && [ "$height" -lt 1024 ]; then
    echo "Note: logo.png is ${width}x${height}, so the icon may look soft at large sizes."
fi
if [ "$width" -ne "$height" ] && [ "$alpha" = "no" ]; then
    echo "Note: logo.png isn't square and has no transparency, so the icon will have black bars."
fi

# ---- Build in a temporary folder, which macOS clears out by itself. Signing can fail
#      in folders synced by iCloud, because iCloud adds its own attributes to files.

WORK="$(mktemp -d "${TMPDIR:-/tmp}/llm-chat-build.XXXXXX")"
APP="$WORK/$APP_NAME.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" "$WORK/AppIcon.iconset"

echo "Making the icon..."
sips -Z 1024 "$LOGO" --out "$WORK/fitted.png" >/dev/null
sips -p 1024 1024 "$WORK/fitted.png" --out "$WORK/square.png" >/dev/null
for size in 16 32 128 256 512; do
    double=$((size * 2))
    sips -z $size $size "$WORK/square.png" --out "$WORK/AppIcon.iconset/icon_${size}x${size}.png" >/dev/null
    sips -z $double $double "$WORK/square.png" --out "$WORK/AppIcon.iconset/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$WORK/AppIcon.iconset" -o "$APP/Contents/Resources/AppIcon.icns"

echo "Assembling the app..."
cp "$SOURCE/chat.py" "$SOURCE/$APP_NAME.command" "$APP/Contents/Resources/"
chmod 755 "$APP/Contents/Resources/$APP_NAME.command"

cat > "$APP/Contents/MacOS/launcher" <<LAUNCHER
#!/bin/bash
# An app has no terminal of its own, so hand over to Terminal
exec /usr/bin/open -a Terminal "\$(cd "\$(dirname "\$0")/../Resources" && pwd)/$APP_NAME.command"
LAUNCHER
chmod 755 "$APP/Contents/MacOS/launcher"

# LSUIElement: the launcher quits at once, so don't show a second Dock icon for it
cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key><string>$APP_NAME</string>
    <key>CFBundleDisplayName</key><string>$APP_NAME</string>
    <key>CFBundleIdentifier</key><string>$BUNDLE_ID</string>
    <key>CFBundleVersion</key><string>$VERSION</string>
    <key>CFBundleShortVersionString</key><string>$VERSION</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleExecutable</key><string>launcher</string>
    <key>CFBundleIconFile</key><string>AppIcon</string>
    <key>LSMinimumSystemVersion</key><string>12.0</string>
    <key>LSArchitecturePriority</key><array><string>arm64</string></array>
    <key>LSUIElement</key><true/>
</dict>
</plist>
PLIST
plutil -lint -s "$APP/Contents/Info.plist"

echo "Signing..."
xattr -cr "$APP"
codesign --force --sign "$IDENTITY" "$APP"
codesign --verify --strict "$APP"

# ---- Put it in place, moving any previous version into the temporary folder

if [ -e "$DEST" ]; then
    mv "$DEST" "$WORK/previous.app"
fi
ditto "$APP" "$DEST"
touch "$DEST"  # prompts Finder to refresh the icon
codesign --verify "$DEST"

echo "Done: $DEST"
