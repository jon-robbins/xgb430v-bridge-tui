#!/usr/bin/env bash
set -euo pipefail

# Build, Developer-ID sign, optionally notarize+staple, and package
# XGB430v Bridge.app into a double-clickable macOS DMG.
#
# Usage:
#   ./scripts/build-macos-dmg.sh
#   SIGN_IDENTITY="Developer ID Application: ..." NOTARY_PROFILE="xgb430v-notary" ./scripts/build-macos-dmg.sh
#
# To store notarization credentials once (keeps Apple ID password in Keychain):
#   xcrun notarytool store-credentials "xgb430v-notary" \
#     --apple-id "you@example.com" --team-id "YOUR_TEAM_ID"

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

VERSION="${VERSION:-$(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')}"
ARCH="$(uname -m)"
APP_NAME="XGB430v Bridge.app"
BUNDLE_ID="${BUNDLE_ID:-com.jonrobbins.xgb430v-bridge}"
ENTITLEMENTS="$ROOT_DIR/packaging/macos/entitlements.plist"
DIST_DIR="$ROOT_DIR/dist"
APP_PATH="$DIST_DIR/$APP_NAME"
DMG_NAME="XGB430v-Bridge-macos-${ARCH}.dmg"
DMG_PATH="$DIST_DIR/$DMG_NAME"

# Auto-detect Developer ID Application identity if not provided
if [[ -z "${SIGN_IDENTITY:-}" ]]; then
  SIGN_IDENTITY="$(security find-identity -v -p codesigning | sed -n 's/.*"Developer ID Application: \([^"]*\)".*/Developer ID Application: \1/p' | head -n 1 || true)"
fi

echo "==> Building XGB430v Bridge v${VERSION} (${ARCH})"
rm -rf "$APP_PATH" "$DMG_PATH" "$DIST_DIR/xgb430v-bridge-cli" "$DIST_DIR/dmg-staging"

echo "==> 1/5 Building PyInstaller --onedir payload"
uv sync
uv pip install pyinstaller
uv run pyinstaller \
  --noconfirm \
  --clean \
  --onedir \
  --name xgb430v-bridge \
  --specpath "$ROOT_DIR/build" \
  --distpath "$DIST_DIR/pyi" \
  --collect-submodules questionary \
  --collect-submodules rich \
  src/xgb430v_bridge/cli.py

echo "==> 2/5 Assembling ${APP_NAME}"
mkdir -p "$APP_PATH/Contents/MacOS" "$APP_PATH/Contents/Resources"
mv "$DIST_DIR/pyi/xgb430v-bridge" "$APP_PATH/Contents/Resources/cli"
rm -rf "$DIST_DIR/pyi"

clang -arch "$ARCH" -O2 -Wall -Wextra -mmacosx-version-min=12.0 \
  "$ROOT_DIR/packaging/macos/launcher.c" \
  -o "$APP_PATH/Contents/MacOS/XGB430vBridge"

clang -arch "$ARCH" -O2 -Wall -Wextra -mmacosx-version-min=12.0 \
  "$ROOT_DIR/packaging/macos/tty_runner.c" \
  -o "$APP_PATH/Contents/MacOS/xgb430v-bridge-tty"

cat > "$APP_PATH/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleDevelopmentRegion</key>
    <string>en</string>
    <key>CFBundleDisplayName</key>
    <string>XGB430v Bridge</string>
    <key>CFBundleExecutable</key>
    <string>XGB430vBridge</string>
    <key>CFBundleIdentifier</key>
    <string>${BUNDLE_ID}</string>
    <key>CFBundleInfoDictionaryVersion</key>
    <string>6.0</string>
    <key>CFBundleName</key>
    <string>XGB430v Bridge</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>${VERSION}</string>
    <key>CFBundleVersion</key>
    <string>${VERSION}</string>
    <key>LSMinimumSystemVersion</key>
    <string>12.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
</dict>
</plist>
EOF

# Smoke-test bundled CLI before signing
"$APP_PATH/Contents/Resources/cli/xgb430v-bridge" --help >/dev/null
"$APP_PATH/Contents/Resources/cli/xgb430v-bridge" --version

if [[ -n "$SIGN_IDENTITY" ]]; then
  echo "==> 3/5 Signing all Mach-O binaries inside ${APP_NAME} with: ${SIGN_IDENTITY}"
  # Sign every nested Mach-O binary/dylib/so deep-first
  while IFS= read -r -d '' bin; do
    if file -b "$bin" | grep -q "Mach-O"; then
      codesign --force --options runtime --timestamp \
        --entitlements "$ENTITLEMENTS" \
        --sign "$SIGN_IDENTITY" \
        "$bin"
    fi
  done < <(find "$APP_PATH/Contents/Resources/cli" -type f -print0)

  codesign --force --options runtime --timestamp \
    --entitlements "$ENTITLEMENTS" \
    --sign "$SIGN_IDENTITY" \
    "$APP_PATH/Contents/MacOS/xgb430v-bridge-tty"

  codesign --force --options runtime --timestamp \
    --entitlements "$ENTITLEMENTS" \
    --sign "$SIGN_IDENTITY" \
    "$APP_PATH/Contents/MacOS/XGB430vBridge"

  codesign --force --options runtime --timestamp \
    --entitlements "$ENTITLEMENTS" \
    --sign "$SIGN_IDENTITY" \
    "$APP_PATH"

  echo "==> Verifying code signature"
  codesign --verify --deep --strict --verbose=2 "$APP_PATH"
  # Re-verify signed CLI executes cleanly under Hardened Runtime
  "$APP_PATH/Contents/Resources/cli/xgb430v-bridge" --version
else
  echo "==> 3/5 Skipping Developer ID signing (no Developer ID Application identity found)"
fi

if [[ -n "${NOTARY_PROFILE:-}" && -n "$SIGN_IDENTITY" ]]; then
  echo "==> 4/5 Notarizing and stapling ${APP_NAME} (profile: ${NOTARY_PROFILE})"
  APP_ZIP="$DIST_DIR/XGB430v-Bridge-app.zip"
  rm -f "$APP_ZIP"
  ditto -c -k --keepParent "$APP_PATH" "$APP_ZIP"
  xcrun notarytool submit "$APP_ZIP" --keychain-profile "$NOTARY_PROFILE" --wait
  rm -f "$APP_ZIP"
  xcrun stapler staple "$APP_PATH"
  xcrun stapler validate "$APP_PATH"
else
  echo "==> 4/5 Skipping .app notarization (set NOTARY_PROFILE to enable)"
fi

echo "==> 5/5 Creating ${DMG_NAME}"
STAGING="$DIST_DIR/dmg-staging"
mkdir -p "$STAGING"
cp -R "$APP_PATH" "$STAGING/"
ln -s /Applications "$STAGING/Applications"

hdiutil create \
  -volname "XGB430v Bridge" \
  -srcfolder "$STAGING" \
  -ov \
  -format UDZO \
  "$DMG_PATH"
rm -rf "$STAGING"

if [[ -n "$SIGN_IDENTITY" ]]; then
  codesign --force --timestamp --sign "$SIGN_IDENTITY" "$DMG_PATH"
  codesign --verify --verbose=2 "$DMG_PATH"
fi

if [[ -n "${NOTARY_PROFILE:-}" && -n "$SIGN_IDENTITY" ]]; then
  echo "==> Notarizing and stapling ${DMG_NAME}"
  xcrun notarytool submit "$DMG_PATH" --keychain-profile "$NOTARY_PROFILE" --wait
  xcrun stapler staple "$DMG_PATH"
  xcrun stapler validate "$DMG_PATH"
  spctl --assess --type open --context context:primary-signature -vv "$DMG_PATH" || true
fi

ls -lh "$DMG_PATH"
echo "==> Done: $DMG_PATH"
