#!/usr/bin/env bash
# Downloads the Kokoro-82M TTS model used by the Ground Control Voice Agent and stages it in
# backend/_bundled_models/kokoro-82m (macOS counterpart of scripts/fetch-kokoro-model.ps1).
# Every file is verified against the committed SHA256SUMS; already staged files are skipped.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
TARGET="$ROOT/backend/_bundled_models/kokoro-82m"
SUMS_FILE="$TARGET/SHA256SUMS"

HF_REVISION="1939ad2a8e416c0acfeecc08a694d14ef25f2231"
MODEL_URL="https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/$HF_REVISION/onnx/model_q8f16.onnx"
VOICES_URL="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"
FILES="model_q8f16.onnx voices-v1.0.bin"

FORCE=0
for arg in "$@"; do
  case "$arg" in
    --force) FORCE=1 ;;
    *) echo "Unknown argument: $arg" >&2; exit 2 ;;
  esac
done

if [[ ! -f "$SUMS_FILE" ]]; then
  echo "Pinned checksums not found: $SUMS_FILE" >&2
  exit 1
fi

sha256() { shasum -a 256 "$1" | awk '{print tolower($1)}'; }

expected_for() {
  awk -v n="$1" '{ name=$2; sub(/^\*/, "", name); if (name == n) { print tolower($1); found=1 } } END { if (!found) exit 1 }' "$SUMS_FILE"
}

for name in $FILES; do
  if ! expected="$(expected_for "$name")"; then
    echo "No pinned checksum for $name in $SUMS_FILE" >&2
    exit 1
  fi
  case "$name" in
    model_q8f16.onnx) url="$MODEL_URL" ;;
    voices-v1.0.bin) url="$VOICES_URL" ;;
    *) echo "No download source for $name" >&2; exit 1 ;;
  esac
  destination="$TARGET/$name"
  if [[ "$FORCE" -eq 0 && -f "$destination" && "$(sha256 "$destination")" == "$expected" ]]; then
    echo "Already staged and verified: $name"
    continue
  fi
  partial="$destination.partial"
  echo "Downloading $name ..."
  if ! curl -fL --retry 3 -o "$partial" "$url"; then
    rm -f "$partial"
    echo "Download of $name failed" >&2
    exit 1
  fi
  actual="$(sha256 "$partial")"
  if [[ "$actual" != "$expected" ]]; then
    rm -f "$partial"
    echo "Checksum mismatch for $name: expected $expected, got $actual" >&2
    exit 1
  fi
  mv -f "$partial" "$destination"
  echo "Staged and verified: $name"
done

echo "Kokoro-82M model ready: $TARGET"
