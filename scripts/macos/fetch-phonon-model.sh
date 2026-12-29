#!/usr/bin/env bash
# Downloads Phonon-2 through fermion and stages it in backend/_bundled_models/phonon-2
# (macOS counterpart of scripts/fetch-phonon-model.ps1). Idempotent.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
FERMION="$ROOT/.venv-phonon/bin/fermion"
CACHE_DIR="$ROOT/cache/fermion-download"
TARGET="$ROOT/backend/_bundled_models/phonon-2"
SUMS_FILE="$TARGET/SHA256SUMS"
MODEL_FILES="config.json packed_manifest.json model.fermion"

sha256() { shasum -a 256 "$1" | awk '{print tolower($1)}'; }

is_staged() {
  [[ -f "$SUMS_FILE" ]] || return 1
  local count=0
  while IFS= read -r line; do
    [[ -z "${line// }" ]] && continue
    local expected name path
    read -r expected name <<<"$line"
    name="${name#\*}"
    path="$TARGET/$name"
    [[ -f "$path" ]] || return 1
    [[ "$(sha256 "$path")" == "$(echo "$expected" | tr '[:upper:]' '[:lower:]')" ]] || return 1
    count=$((count + 1))
  done <"$SUMS_FILE"
  [[ "$count" -gt 0 ]] || return 1
  for required in $MODEL_FILES; do
    grep -qE "[[:space:]]\*?${required}$" "$SUMS_FILE" || return 1
  done
  return 0
}

if is_staged; then
  echo "Phonon-2 model already staged and verified: $TARGET"
  exit 0
fi

if [[ ! -x "$FERMION" ]]; then
  echo "fermion not found. Run scripts/macos/setup-phonon-dev.sh first." >&2
  exit 1
fi

mkdir -p "$CACHE_DIR"
# fermion requires an AUDIO positional even with --download-only; the file is never read.
if ! FERMION_CACHE_DIR="$CACHE_DIR" HF_HUB_OFFLINE=0 "$FERMION" transcribe phonon-2 download-only.wav --download-only; then
  echo "fermion download failed" >&2
  exit 1
fi

weights="$(find "$CACHE_DIR" -type f -name 'model.fermion' -path '*/model_phonon2_*' | head -n 1)"
if [[ -z "$weights" ]]; then
  echo "Unpacked Phonon-2 model not found under $CACHE_DIR" >&2
  exit 1
fi
source_dir="$(dirname "$weights")"
mkdir -p "$TARGET"
for name in $MODEL_FILES; do
  if [[ ! -f "$source_dir/$name" ]]; then
    echo "Missing $name in $source_dir" >&2
    exit 1
  fi
  cp -f "$source_dir/$name" "$TARGET/$name"
done

: >"$SUMS_FILE"
for name in $MODEL_FILES; do
  printf '%s  %s\n' "$(sha256 "$TARGET/$name")" "$name" >>"$SUMS_FILE"
done

echo "Staged Phonon-2 model: $TARGET"
