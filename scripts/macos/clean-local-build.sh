#!/usr/bin/env bash
# Removes only gitignored build output that can be regenerated locally.
# Never touches /Applications/Ground Control.app, model caches, .venv or node_modules.
set -euo pipefail

DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --) ;;
    --dry-run) DRY_RUN=1 ;;
    -h|--help)
      echo "Usage: scripts/macos/clean-local-build.sh [--dry-run]"
      exit 0
      ;;
    *) echo "Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
if [[ ! -f "$ROOT/package.json" || ! -d "$ROOT/backend/groundcontrol" ]]; then
  echo "Refusing cleanup: repository root marker missing at $ROOT" >&2
  exit 1
fi

# Keep this list explicit. Cleanup must never walk outside documented build outputs.
PATHS=(
  "apps/desktop/src-tauri/target"
  "apps/desktop/src-tauri/_internal"
  "apps/desktop/src-tauri/binaries"
  "apps/desktop/src-tauri/phonon-worker"
  "apps/desktop/src-tauri/tinyasr-worker"
  "apps/desktop/src-tauri/voice-worker"
  "apps/desktop/src-tauri/apple-polish/ground-control-apple-polish"
  "backend/build"
  "backend/dist"
  "native/tinyasr/target"
  "apps/desktop/test-results"
  "apps/desktop/playwright-report"
  "temp"
)

total_kb=0
for relative in "${PATHS[@]}"; do
  target="$ROOT/$relative"
  if [[ ! -e "$target" && ! -L "$target" ]]; then
    continue
  fi
  size_kb="$(du -sk "$target" | awk '{print $1}')"
  total_kb=$((total_kb + size_kb))
  if [[ "$DRY_RUN" -eq 1 ]]; then
    printf 'Would remove %s (%.1f MB)\n' "$relative" "$(awk -v kb="$size_kb" 'BEGIN {print kb / 1024}')"
  else
    rm -rf -- "$target"
    printf 'Removed %s (%.1f MB)\n' "$relative" "$(awk -v kb="$size_kb" 'BEGIN {print kb / 1024}')"
  fi
done

verb="Would free"
if [[ "$DRY_RUN" -eq 0 ]]; then
  verb="Freed"
fi
printf '%s %.1f MB of regenerated build output\n' "$verb" "$(awk -v kb="$total_kb" 'BEGIN {print kb / 1024}')"
