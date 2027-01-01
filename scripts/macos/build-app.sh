#!/usr/bin/env bash
# Builds the native macOS Ground Control app bundle (.app + .dmg) for Apple Silicon.
#
# Prepares the PyInstaller sidecar and workers when missing, then runs `tauri build`
# with tauri.macos.conf.json (native traffic lights, app + dmg targets, Info.plist and
# entitlements). Outputs live under apps/desktop/src-tauri/target/<triple>/release/bundle/.
set -euo pipefail
# shellcheck source=scripts/macos/lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

SKIP_PREPARE=0
INSTALL_DEPS=0
DEBUG_BUILD=0
for arg in "$@"; do
  case "$arg" in
    --skip-prepare) SKIP_PREPARE=1 ;;
    --install) INSTALL_DEPS=1 ;;
    --debug) DEBUG_BUILD=1 ;;
    -h|--help)
      echo "Usage: scripts/macos/build-app.sh [--skip-prepare] [--install] [--debug]"
      exit 0
      ;;
    *) fail "Unknown argument: $arg" ;;
  esac
done

log_step "Checking the app toolchain"
command -v node >/dev/null || fail "node is not on PATH"
command -v pnpm >/dev/null || fail "pnpm is not on PATH"
if [[ -f "$HOME/.cargo/env" ]]; then
  # shellcheck disable=SC1091
  source "$HOME/.cargo/env"
fi
command -v cargo >/dev/null || fail "cargo is not on PATH (install Rust with rustup)"
[[ "$(uname -m)" == "arm64" ]] || log_warn "Building on $(uname -m); Ground Control ships Apple Silicon builds"

if [[ "$SKIP_PREPARE" -eq 0 ]]; then
  if [[ ! -f "$TAURI_DIR/binaries/ground-control-backend-$TARGET_TRIPLE" || ! -d "$TAURI_DIR/_internal" ]]; then
    bash "$MACOS_SCRIPT_DIR/build-sidecar.sh"
  fi
  if [[ ! -x "$TAURI_DIR/voice-worker/ground-control-voice-worker" ]]; then
    bash "$MACOS_SCRIPT_DIR/build-workers.sh" --voice-only
  fi
  if [[ ! -x "$TAURI_DIR/phonon-worker/ground-control-phonon-worker" ]]; then
    if [[ -x "$PHONON_VENV_PYTHON" ]]; then
      bash "$MACOS_SCRIPT_DIR/build-workers.sh" --phonon-only
    else
      log_warn "Skipping the Phonon-2 worker (.venv-phonon missing - run scripts/macos/setup-phonon-dev.sh)"
    fi
  fi
  if [[ ! -x "$TAURI_DIR/tinyasr-worker/ground-control-tinyasr-worker" ]]; then
    bash "$MACOS_SCRIPT_DIR/build-workers.sh" --tinyasr-only
  fi
fi

log_step "Checking Tauri bundle inputs"
require_file "$TAURI_DIR/binaries/ground-control-backend-$TARGET_TRIPLE"
require_file "$TAURI_DIR/resources/THIRD_PARTY_NOTICES.txt"
[[ -d "$TAURI_DIR/_internal" ]] || fail "Missing $TAURI_DIR/_internal (run scripts/macos/build-sidecar.sh)"
[[ -d "$TAURI_DIR/voice-worker" ]] || fail "Missing $TAURI_DIR/voice-worker (run scripts/macos/build-workers.sh --voice-only)"
[[ -d "$TAURI_DIR/tinyasr-worker" ]] || fail "Missing $TAURI_DIR/tinyasr-worker (run scripts/macos/build-workers.sh --tinyasr-only)"
if [[ ! -d "$TAURI_DIR/phonon-worker" ]]; then
  mkdir -p "$TAURI_DIR/phonon-worker"
fi
if [[ ! -x "$TAURI_DIR/apple-polish/ground-control-apple-polish" ]] && [[ "$(uname -s)" == "Darwin" ]]; then
  if bash "$MACOS_SCRIPT_DIR/build-apple-polish.sh"; then
    :
  else
    log_warn "Apple Foundation Models helper unavailable on this SDK; Qwen Local Polish remains enabled"
  fi
fi

log_step "Verifying the installer contains no bundled model weights"
model_weights="$(find "$TAURI_DIR/binaries" "$TAURI_DIR/_internal" \
  "$TAURI_DIR/phonon-worker" "$TAURI_DIR/tinyasr-worker" "$TAURI_DIR/voice-worker" "$TAURI_DIR/apple-polish" \
  -type f \( -name '*.fermion' -o -name '*.safetensors' -o -name '*.gguf' \
  -o -name 'model.bin' -o -name 'model_q8f16.onnx' -o -name 'voices-v1.0.bin' \
  -o -name '*.tzf' -o -name '*.tzf.gz' -o -name '*.tpar' -o -name '*.tpar.gz' \
  -o -name 'tinylid.bin' -o -name 'tinylid.bin.gz' \
  -o -name 'silero_vad.onnx' -o -name 'silero_vad.onnx.gz' \) \
  2>/dev/null | sed -n '1p')"
if [[ -n "$model_weights" ]]; then
  fail "Model weight found in bundle inputs: $model_weights. Installers must download models on demand."
fi
log_ok "No speech, polish, or voice model weights in bundle inputs"

if [[ "$INSTALL_DEPS" -eq 1 ]]; then
  log_step "Installing frontend dependencies"
  (cd "$REPO_ROOT" && pnpm install --frozen-lockfile)
fi

# Build the .app only: the Python runtime is relocated and the bundle is signed below, then
# the DMG and updater archive are produced from that finished app. Updater artifacts are
# signed by this script after post-processing, so Tauri's own updater step stays off.
TAURI_ARGS=(build --target "$TARGET_TRIPLE" --bundles app)
if [[ "$DEBUG_BUILD" -eq 1 ]]; then
  TAURI_ARGS+=(--debug)
fi
TAURI_ARGS+=(--config '{"bundle":{"createUpdaterArtifacts":false}}')

log_step "Building the Tauri app bundle (${TAURI_ARGS[*]})"
# Code signing is done below, after the Python runtime is placed in its final location.
(cd "$REPO_ROOT" && env -u APPLE_SIGNING_IDENTITY -u APPLE_CERTIFICATE CI=true \
  pnpm --filter @ground-control/desktop tauri "${TAURI_ARGS[@]}")

PROFILE="release"
if [[ "$DEBUG_BUILD" -eq 1 ]]; then
  PROFILE="debug"
fi
BUNDLE_DIR="$TAURI_DIR/target/$TARGET_TRIPLE/$PROFILE/bundle"
APP_BUNDLE="$BUNDLE_DIR/macos/Ground Control.app"
DMG_DIR="$BUNDLE_DIR/dmg"

[[ -d "$APP_BUNDLE" ]] || fail "Expected app bundle not found: $APP_BUNDLE"

# Tauri's resource cache can skip or partially reuse ignored directories even when
# _internal changed during the same job. Stage the exact frozen runtime ourselves so
# release builds are deterministic and never depend on bundler cache state.
log_step "Staging the frozen Python runtime into Resources"
[[ -d "$TAURI_DIR/_internal" ]] || fail "Missing frozen Python runtime: $TAURI_DIR/_internal"
if ! find "$TAURI_DIR/_internal" -maxdepth 1 -name 'libpython*.dylib' | grep -q .; then
  fail "Frozen Python runtime is missing libpython under $TAURI_DIR/_internal"
fi
rm -rf "$APP_BUNDLE/Contents/Resources/_internal"
mkdir -p "$APP_BUNDLE/Contents/Resources"
ditto "$TAURI_DIR/_internal" "$APP_BUNDLE/Contents/Resources/_internal"
log_ok "Python runtime staged ($(folder_size_mb "$APP_BUNDLE/Contents/Resources/_internal") MB)"
for _resource in phonon-worker tinyasr-worker voice-worker apple-polish resources; do
  [[ -d "$TAURI_DIR/$_resource" ]] || fail "Missing bundle resource: $TAURI_DIR/$_resource"
  rm -rf "$APP_BUNDLE/Contents/Resources/$_resource"
  ditto "$TAURI_DIR/$_resource" "$APP_BUNDLE/Contents/Resources/$_resource"
done
log_ok "Workers, Apple helper, and notices staged from the verified build inputs"

# PyInstaller's macOS bootloader looks for its runtime in Contents/Frameworks when the
# executable lives in an .app bundle. Keep the runtime under Contents/Resources/_internal
# (sealed as data, so the many payload files and .dist-info folders do not confuse codesign)
# and expose it to the bootloader through a Frameworks symlink.
log_step "Linking the Python runtime into Contents/Frameworks"
require_file "$APP_BUNDLE/Contents/MacOS/ground-control-backend"
[[ -f "$APP_BUNDLE/Contents/Resources/_internal/libpython"*.dylib ]] 2>/dev/null || {
  if ! find "$APP_BUNDLE/Contents/Resources/_internal" -maxdepth 1 -name 'libpython*.dylib' | grep -q .; then
    fail "Python runtime not found under Contents/Resources/_internal (did tauri build copy it?)"
  fi
}
rm -rf "$APP_BUNDLE/Contents/Frameworks"
ln -s "Resources/_internal" "$APP_BUNDLE/Contents/Frameworks"
log_ok "Contents/Frameworks -> Resources/_internal"

# Tauri copies resource symlinks as full files. Restore PyInstaller's relative
# library links before signing to avoid bundling the same native binaries twice.
# MLX needs its dylibs resolved under mlx/lib so the sibling mlx.metallib is found;
# a flattened libmlx.dylib traps during Metal device initialization.
worker_runtime="$APP_BUNDLE/Contents/Resources/phonon-worker/_internal"
for link in "$TAURI_DIR"/phonon-worker/_internal/*.dylib; do
  [[ -L "$link" ]] || continue
  target="$(readlink "$link")"
  case "$target" in
    torch/lib/*.dylib|mlx/lib/*.dylib) ;;
    *) continue ;;
  esac
  require_file "$worker_runtime/$target"
  ln -sf "$target" "$worker_runtime/${link##*/}"
done

log_step "Signing the app bundle"
if [[ -n "${APPLE_SIGNING_IDENTITY:-}" ]]; then
  codesign --force --options runtime --entitlements "$TAURI_DIR/entitlements.plist" \
    --sign "$APPLE_SIGNING_IDENTITY" "$APP_BUNDLE" >/dev/null 2>&1 \
    || fail "codesign failed with identity $APPLE_SIGNING_IDENTITY"
  log_ok "Signed with $APPLE_SIGNING_IDENTITY (hardened runtime)"
else
  # Ad-hoc signatures pin macOS TCC grants (Accessibility, Screen Recording, Microphone) to
  # the binary cdhash, which changes on every rebuild - permissions would be asked again
  # for each build. Signing with an identifier-only designated requirement keeps grants
  # valid across rebuilds (the release Developer ID path keeps the normal requirements).
  sign_stable_requirement() {
    local binary="$1" identifier="$2"
    [[ -f "$binary" ]] || return 0
    codesign --force --sign - --identifier "$identifier" \
      --requirements "=designated => identifier \"$identifier\"" \
      "$binary" >/dev/null 2>&1 || fail "ad-hoc codesign failed for $binary"
  }
  sign_stable_requirement "$APP_BUNDLE/Contents/MacOS/ground-control-backend" "com.groundcontrol.app.backend"
  sign_stable_requirement \
    "$APP_BUNDLE/Contents/Resources/phonon-worker/ground-control-phonon-worker" \
    "com.groundcontrol.app.phonon-worker"
  sign_stable_requirement \
    "$APP_BUNDLE/Contents/Resources/voice-worker/ground-control-voice-worker" \
    "com.groundcontrol.app.voice-worker"
  sign_stable_requirement \
    "$APP_BUNDLE/Contents/Resources/tinyasr-worker/ground-control-tinyasr-worker" \
    "com.groundcontrol.app.tinyasr-worker"
  codesign --force --sign - \
    --requirements '=designated => identifier "com.groundcontrol.app"' \
    "$APP_BUNDLE" >/dev/null 2>&1 || fail "ad-hoc codesign failed"
  log_ok "Ad-hoc signed $APP_BUNDLE (no Developer ID set; stable designated requirements)"
fi

log_step "Verifying the app bundle"
du -sh "$APP_BUNDLE" | awk '{print "App bundle size: " $1}'
if codesign --verify --strict "$APP_BUNDLE" >/dev/null 2>&1; then
  log_ok "Code signature valid"
else
  fail "Code signature verification failed"
fi
plutil -p "$APP_BUNDLE/Contents/Info.plist" | grep -E "NSMicrophoneUsageDescription|CFBundleIdentifier|LSMinimumSystemVersion" || true

APP_VERSION="$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$TAURI_DIR/tauri.conf.json")"
DMG_PATH="$DMG_DIR/GROUNDCONTROL_${APP_VERSION}_aarch64.dmg"

log_step "Creating the DMG from the signed app"
mkdir -p "$DMG_DIR"
STAGING="$(mktemp -d "${TMPDIR:-/tmp}/ground-control-dmg.XXXXXX")"
trap 'rm -rf "$STAGING"' EXIT
ditto "$APP_BUNDLE" "$STAGING/Ground Control.app"
ln -s /Applications "$STAGING/Applications"
hdiutil create -volname "Ground Control" -srcfolder "$STAGING" -ov -format UDZO "$DMG_PATH" >/dev/null \
  || fail "hdiutil could not create the DMG"
rm -rf "$STAGING"
log_ok "DMG written: $DMG_PATH ($(du -h "$DMG_PATH" | awk '{print $1}'))"

if [[ -n "${TAURI_SIGNING_PRIVATE_KEY:-}" ]]; then
  log_step "Creating and signing the updater archive"
  TARBALL="$BUNDLE_DIR/macos/GROUNDCONTROL_${APP_VERSION}_aarch64.app.tar.gz"
  tar -czf "$TARBALL" -C "$BUNDLE_DIR/macos" "Ground Control.app"
  (cd "$REPO_ROOT" && pnpm --filter @ground-control/desktop tauri signer sign "$TARBALL") \
    || fail "tauri signer sign failed"
  log_ok "Updater artifacts: $TARBALL(.sig)"
else
  log_warn "TAURI_SIGNING_PRIVATE_KEY is not set - skipping the signed updater archive (.app.tar.gz/.sig)"
fi

echo
echo "App bundle: $APP_BUNDLE"
ls -lh "$DMG_PATH" "$APP_BUNDLE"
echo "Build complete."
