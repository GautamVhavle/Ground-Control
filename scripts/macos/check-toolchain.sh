#!/usr/bin/env bash
# Verifies the macOS development toolchain required to build and run Ground Control.
set -euo pipefail

# rustup installs into ~/.cargo/bin, which a non-login shell may not have on PATH.
if [ -f "$HOME/.cargo/env" ]; then
  # shellcheck disable=SC1091
  . "$HOME/.cargo/env"
fi
export PATH="$HOME/.cargo/bin:$PATH"

fail=0
check() {
  local name="$1"; shift
  if command -v "$name" >/dev/null 2>&1; then
    printf 'OK   %-12s %s\n' "$name" "$("$@" 2>&1 | head -1)"
  else
    printf 'MISS %-12s %s\n' "$name" "not found on PATH"
    fail=1
  fi
}

echo "== Ground Control macOS toolchain =="
uname -sm
check node node --version
check pnpm pnpm --version
check uv uv --version
check rustc rustc --version
check cargo cargo --version
check clang clang --version
check xcode-select xcode-select -p
check pkg-config pkg-config --version

for tool in iconutil codesign hdiutil; do
  if command -v "$tool" >/dev/null 2>&1; then
    printf 'OK   %-12s present\n' "$tool"
  else
    printf 'MISS %-12s required\n' "$tool"
    fail=1
  fi
done

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
if [ -x "$ROOT/.venv/bin/python" ]; then
  echo "OK   .venv        $("$ROOT/.venv/bin/python" --version)"
else
  echo "MISS .venv        run: uv venv .venv --python 3.12 && uv pip install -e 'backend[all,dev,packaging]'"
  fail=1
fi

exit "$fail"
