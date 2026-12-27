#!/bin/bash
# Run on the native macOS runner with the extracted, clean setup payload.
set -eu
source_dir=$1
target=$(cat "$source_dir/PLATFORM.txt")
case "$target-$(uname -m)" in
    macos-arm64-arm64|macos-x64-x86_64) ;;
    *) echo "Wrong architecture for $target" >&2; exit 1 ;;
esac
stage=$(mktemp -d)
app="$stage/SubMintAI.app"
resource="$app/Contents/Resources"
mkdir -p "$resource" "$app/Contents/MacOS"
ditto "$source_dir" "$resource/setup"
install -m 755 scripts/macos-launch.sh "$app/Contents/MacOS/SubMintAI"
sips -s format icns "$source_dir/app/SubMintAI.ico" --out "$resource/SubMintAI.icns"
cat >"$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key><string>SubMintAI</string>
    <key>CFBundleIconFile</key><string>SubMintAI.icns</string>
    <key>CFBundleIdentifier</key><string>com.dakun666.SubMintAI</string>
    <key>CFBundleName</key><string>SubMintAI</string>
    <key>CFBundlePackageType</key><string>APPL</string>
    <key>CFBundleShortVersionString</key><string>0.1.0</string>
    <key>CFBundleVersion</key><string>1</string>
</dict>
</plist>
PLIST
plutil -lint "$app/Contents/Info.plist"
codesign --force --sign - "$app"
codesign --verify "$app"
ln -s /Applications "$stage/Applications"
image="dist/SubMintAI-0.1.0-$target.dmg"
hdiutil create -quiet -volname SubMintAI -srcfolder "$stage" -format UDZO "$image"
hdiutil verify "$image"
mount=$(mktemp -d)
hdiutil attach -readonly -nobrowse -mountpoint "$mount" "$image"
trap 'hdiutil detach "$mount"' EXIT
"$mount/SubMintAI.app/Contents/MacOS/SubMintAI" --install-only
