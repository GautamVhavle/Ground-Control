#!/usr/bin/env bash
# Builds the signed macOS app + updater archive and writes latest.json.
set -euo pipefail
# shellcheck source=scripts/macos/lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

SKIP_BUILD=0
for arg in "$@"; do
  case "$arg" in
    --skip-build) SKIP_BUILD=1 ;;
    -h|--help)
      echo "Usage: scripts/macos/release-update.sh [--skip-build]"
      exit 0
      ;;
    *) fail "Unknown argument: $arg" ;;
  esac
done

[[ -n "${TAURI_SIGNING_PRIVATE_KEY:-}" ]] || fail "TAURI_SIGNING_PRIVATE_KEY is required"
[[ -n "${TAURI_SIGNING_PRIVATE_KEY_PASSWORD:-}" ]] || fail "TAURI_SIGNING_PRIVATE_KEY_PASSWORD is required"

APP_VERSION="$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["version"])' "$TAURI_DIR/tauri.conf.json")"
TAG="${GITHUB_REF_NAME:-v${APP_VERSION}}"
[[ "$TAG" == "v${APP_VERSION}" ]] || fail "Git tag $TAG does not match tauri.conf.json version $APP_VERSION"

if [[ "$SKIP_BUILD" -eq 0 ]]; then
  bash "$MACOS_SCRIPT_DIR/build-app.sh" --skip-prepare
fi

ARTIFACT_DIR="$TAURI_DIR/target/$TARGET_TRIPLE/release/bundle/macos"
DMG_DIR="$TAURI_DIR/target/$TARGET_TRIPLE/release/bundle/dmg"
DMG="$DMG_DIR/GROUNDCONTROL_${APP_VERSION}_aarch64.dmg"
ARCHIVE="$ARTIFACT_DIR/GROUNDCONTROL_${APP_VERSION}_aarch64.app.tar.gz"
SIGNATURE="$ARCHIVE.sig"
MANIFEST="$ARTIFACT_DIR/latest.json"
NOTES="$ARTIFACT_DIR/release-notes.md"

require_file "$DMG"
require_file "$ARCHIVE"
require_file "$SIGNATURE"
require_file "$REPO_ROOT/CHANGELOG.md"

log_step "Writing and validating latest.json"
/usr/bin/python3 "$MACOS_SCRIPT_DIR/build-update-manifest.py" \
  --version "$APP_VERSION" \
  --archive "$ARCHIVE" \
  --signature "$SIGNATURE" \
  --changelog "$REPO_ROOT/CHANGELOG.md" \
  --output "$MANIFEST"
/usr/bin/python3 "$MACOS_SCRIPT_DIR/build-update-manifest.py" --validate "$MANIFEST"

/usr/bin/python3 - "$MACOS_SCRIPT_DIR/build-update-manifest.py" "$REPO_ROOT/CHANGELOG.md" "$APP_VERSION" "$NOTES" <<'PY'
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

manifest_script, source, version, output = sys.argv[1:]
spec = spec_from_file_location("update_manifest", manifest_script)
module = module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)
notes = module.changelog_notes(Path(source).read_text(encoding="utf-8"), version)
Path(output).write_text(notes + "\n", encoding="utf-8")
PY

printf '\nRelease artifacts:\n'
ls -lh "$DMG" "$ARCHIVE" "$SIGNATURE" "$MANIFEST" "$NOTES"
