# shellcheck shell=bash
# Shared helpers for scripts/macos/*.sh. Written for the stock macOS bash 3.2.

MACOS_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$MACOS_SCRIPT_DIR/../.." && pwd)"
BACKEND_DIR="$REPO_ROOT/backend"
TAURI_DIR="$REPO_ROOT/apps/desktop/src-tauri"
VENV_PYTHON="$REPO_ROOT/.venv/bin/python"
PHONON_VENV_PYTHON="$REPO_ROOT/.venv-phonon/bin/python"
TARGET_TRIPLE="${TAURI_TARGET_TRIPLE:-aarch64-apple-darwin}"

log_step() { printf '\n==> %s\n' "$*"; }
log_ok() { printf '[OK] %s\n' "$*"; }
log_warn() { printf '[WARN] %s\n' "$*" >&2; }
fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

folder_size_mb() {
  du -sm "$1" | awk '{print $1}'
}

sha256() {
  shasum -a 256 "$1" | awk '{print tolower($1)}'
}

require_file() {
  [[ -f "$1" ]] || fail "Required file not found: $1"
}

# Verify every entry of <dir>/SHA256SUMS against the files in <dir>; fails on any mismatch.
verify_sha256sums() {
  local dir="$1"
  local sums="$dir/SHA256SUMS"
  require_file "$sums"
  local verified=0
  local line expected name path actual
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -z "${line// }" ]] && continue
    expected="$(echo "$line" | awk '{print tolower($1)}')"
    name="$(echo "$line" | awk '{print $2}' | sed 's/^\*//')"
    path="$dir/$name"
    [[ -f "$path" ]] || fail "File listed in $sums is missing: $path"
    actual="$(sha256 "$path")"
    [[ "$actual" == "$expected" ]] || fail "Checksum mismatch for $name in $dir"
    verified=$((verified + 1))
  done <"$sums"
  [[ "$verified" -gt 0 ]] || fail "No checksums found in $sums"
  echo "$verified"
}

# Ad-hoc sign a Mach-O binary when it is not already validly signed.
ensure_ad_hoc_signature() {
  local binary="$1"
  if codesign --verify "$binary" >/dev/null 2>&1; then
    return 0
  fi
  codesign --force --sign - "$binary" >/dev/null 2>&1 || fail "codesign failed for $binary"
}

# Recursively ad-hoc sign every Mach-O binary in a directory that lacks a valid signature.
ensure_tree_signed() {
  local dir="$1"
  local file
  while IFS= read -r file; do
    ensure_ad_hoc_signature "$file"
  done < <(find "$dir" -type f \( -perm -111 -o -name '*.dylib' -o -name '*.so' \) -print)
}
