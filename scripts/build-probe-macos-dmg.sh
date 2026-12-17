#!/usr/bin/env bash
set -euo pipefail

# Build, optionally Developer-ID sign & notarize, and package
# RouterReclaim Probe.app into a double-clickable macOS DMG.
#
# Usage:
#   ./scripts/build-probe-macos-dmg.sh
#   SIGN_IDENTITY="Developer ID Application: ..." NOTARY_PROFILE="ci-notary" ./scripts/build-probe-macos-dmg.sh

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

VERSION="${VERSION:-$(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')}"
ARCH="$(uname -m)"
APP_BUNDLE_NAME="RouterReclaim Probe"
APP_NAME="${APP_BUNDLE_NAME}.app"
BUNDLE_ID="${BUNDLE_ID:-com.jonrobbins.routerreclaim-probe}"
ENTITLEMENTS="$ROOT_DIR/packaging/macos/entitlements.plist"
ICON_PATH="$ROOT_DIR/packaging/icons/RouterReclaim.icns"
DIST_DIR="$ROOT_DIR/dist"
APP_PATH="$DIST_DIR/$APP_NAME"
DMG_NAME="RouterReclaim-Probe-macos-${ARCH}.dmg"
DMG_PATH="$DIST_DIR/$DMG_NAME"
UPLOAD_CFG="$ROOT_DIR/src/xgb430v_bridge/probe_assets/upload_config.json"

cleanup_upload_cfg() {
  rm -f "$UPLOAD_CFG"
}
trap cleanup_upload_cfg EXIT

if [[ -n "${ROUTERRECLAIM_PROBE_UPLOAD_URL:-}" ]]; then
  python3 -c 'import json, os, sys; open(sys.argv[1], "w", encoding="utf-8").write(json.dumps({"upload_url": os.environ["ROUTERRECLAIM_PROBE_UPLOAD_URL"]}))' "$UPLOAD_CFG"
else
  rm -f "$UPLOAD_CFG"
fi

if [[ -z "${SIGN_IDENTITY:-}" ]]; then
  SIGN_IDENTITY="$(security find-identity -v -p codesigning | sed -n 's/.*"Developer ID Application: \([^"]*\)".*/Developer ID Application: \1/p' | head -n 1 || true)"
fi

echo "==> Building ${APP_NAME} v${VERSION} (${ARCH})"
rm -rf "$APP_PATH" "$DMG_PATH" "$DIST_DIR/${APP_BUNDLE_NAME}" "$DIST_DIR/probe-dmg-staging"

echo "==> 1/5 Syncing GUI dependencies & installing PyInstaller"
uv sync --extra gui
uv pip install pyinstaller

echo "==> 2/5 Building PyInstaller --onedir --windowed .app bundle"
uv run pyinstaller \
  --noconfirm \
  --clean \
  --onedir \
  --windowed \
  --name "$APP_BUNDLE_NAME" \
  --icon "$ICON_PATH" \
  --osx-bundle-identifier "$BUNDLE_ID" \
  --specpath "$ROOT_DIR/build/probe" \
  --workpath "$ROOT_DIR/build/probe" \
  --distpath "$DIST_DIR" \
  --add-data "$ROOT_DIR/src/xgb430v_bridge/probe_assets:xgb430v_bridge/probe_assets" \
  --collect-all webview \
  src/xgb430v_bridge/probe_gui.py

# Remove bare PyInstaller onedir sibling if only .app is needed
rm -rf "$DIST_DIR/${APP_BUNDLE_NAME}"

# Ensure CFBundleShortVersionString reflects package version
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString ${VERSION}" "$APP_PATH/Contents/Info.plist" 2>/dev/null || true
/usr/libexec/PlistBuddy -c "Set :CFBundleVersion ${VERSION}" "$APP_PATH/Contents/Info.plist" 2>/dev/null || true

# Smoke-test bundled probe HTML generation cleanly under --dump-html
"$APP_PATH/Contents/MacOS/$APP_BUNDLE_NAME" --dump-html >/dev/null

if [[ -n "$SIGN_IDENTITY" ]]; then
  echo "==> 3/5 Signing all Mach-O binaries inside ${APP_NAME} with: ${SIGN_IDENTITY}"
  while IFS= read -r -d '' bin; do
    if file -b "$bin" | grep -q "Mach-O"; then
      codesign --force --options runtime --timestamp \
        --entitlements "$ENTITLEMENTS" \
        --sign "$SIGN_IDENTITY" \
        "$bin"
    fi
  done < <(find "$APP_PATH/Contents" -type f -print0)

  codesign --force --options runtime --timestamp \
    --entitlements "$ENTITLEMENTS" \
    --sign "$SIGN_IDENTITY" \
    "$APP_PATH"

  echo "==> Verifying code signature"
  codesign --verify --deep --strict --verbose=2 "$APP_PATH"
else
  echo "==> 3/5 Skipping Developer ID signing (no Developer ID Application identity found)"
fi

if [[ -n "${NOTARY_PROFILE:-}" && -n "$SIGN_IDENTITY" ]]; then
  echo "==> 4/5 Notarizing and stapling ${APP_NAME} (profile: ${NOTARY_PROFILE})"
  APP_ZIP="$DIST_DIR/RouterReclaim-Probe-app.zip"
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
STAGING="$DIST_DIR/probe-dmg-staging"
mkdir -p "$STAGING"
cp -R "$APP_PATH" "$STAGING/"
ln -s /Applications "$STAGING/Applications"

hdiutil create \
  -volname "$APP_BUNDLE_NAME" \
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
