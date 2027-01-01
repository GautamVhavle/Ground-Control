#!/usr/bin/env bash
# Builds the pinned TinyASR Rust runtime as a macOS dynamic library for the isolated worker.
set -euo pipefail
# shellcheck source=scripts/macos/lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

[[ "$(uname -s)" == "Darwin" ]] || fail "TinyASR native build is supported on macOS only"
command -v cargo >/dev/null || fail "cargo is not on PATH (install Rust with rustup)"
if [[ -f "$HOME/.cargo/env" ]]; then
  # shellcheck disable=SC1091
  source "$HOME/.cargo/env"
fi

MANIFEST="$REPO_ROOT/native/tinyasr/Cargo.toml"
DYLIB="$REPO_ROOT/native/tinyasr/target/release/libtinyasr.dylib"
require_file "$MANIFEST"

log_step "Building TinyASR native runtime ($(uname -m))"
cargo build --release --manifest-path "$MANIFEST" --features c-api
require_file "$DYLIB"

symbols="$(nm -gU "$DYLIB")"
for symbol in tinyasr_version tinyasr_load_file tinyasr_file_next tinyasr_free tinylid_load tinylid_detect; do
  grep -q "_${symbol}$" <<<"$symbols" || fail "TinyASR dylib is missing exported symbol $symbol"
done

log_ok "TinyASR dylib ready ($(du -h "$DYLIB" | awk '{print $1}')), $(wc -l <<<"$symbols" | tr -d ' ') exported symbols"
echo "$DYLIB"
