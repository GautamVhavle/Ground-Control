#!/usr/bin/env bash
# Compiles the native FoundationModels helper with a macOS 12 deployment target.
set -euo pipefail
# shellcheck source=scripts/macos/lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

SOURCE="$REPO_ROOT/apps/desktop/native/apple-polish/Sources/GroundControlApplePolish/main.swift"
OUTPUT_DIR="$TAURI_DIR/apple-polish"
OUTPUT="$OUTPUT_DIR/ground-control-apple-polish"
SDK="$(xcrun --show-sdk-path)"

require_file "$SOURCE"
mkdir -p "$OUTPUT_DIR"
swiftc -O -parse-as-library \
  -target arm64-apple-macos12.0 \
  -sdk "$SDK" \
  -framework FoundationModels \
  "$SOURCE" \
  -o "$OUTPUT"
codesign --force --sign - \
  --identifier "com.groundcontrol.app.apple-polish" \
  --requirements '=designated => identifier "com.groundcontrol.app.apple-polish"' \
  "$OUTPUT" >/dev/null 2>&1
"$OUTPUT" status
log_ok "Apple Foundation Models helper built: $OUTPUT"
