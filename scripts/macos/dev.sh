#!/usr/bin/env bash
# Development runner for macOS: starts the Python backend from .venv and launches Tauri dev.
#
# Usage: scripts/macos/dev.sh [--backend-only] [--tauri-only]
#
# Requires Xcode Command Line Tools, Rust, pnpm and a prepared .venv. On first dictation macOS
# prompts for Microphone and Accessibility permissions (see docs/MACOS.md).
set -euo pipefail
# shellcheck source=scripts/macos/lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

BACKEND_ONLY=0
TAURI_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --backend-only) BACKEND_ONLY=1 ;;
    --tauri-only) TAURI_ONLY=1 ;;
    -h|--help)
      echo "Usage: scripts/macos/dev.sh [--backend-only] [--tauri-only]"
      exit 0
      ;;
    *) fail "Unknown argument: $arg" ;;
  esac
done

BACKEND_PID=""
LOG_DIR="$REPO_ROOT/logs"
LOG_FILE="$LOG_DIR/dev-backend.log"

cleanup() {
  if [[ -n "$BACKEND_PID" ]] && kill -0 "$BACKEND_PID" 2>/dev/null; then
    echo
    echo "Stopping the development backend (pid $BACKEND_PID)"
    kill "$BACKEND_PID" 2>/dev/null || true
    wait "$BACKEND_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

start_backend() {
  [[ -x "$VENV_PYTHON" ]] || fail ".venv not found (create it with uv sync from backend/)"
  mkdir -p "$LOG_DIR"
  log_step "Starting the backend (.venv/bin/python -m groundcontrol)"
  echo "Backend log: $LOG_FILE"
  (
    cd "$BACKEND_DIR"
    exec "$VENV_PYTHON" -m groundcontrol
  ) >"$LOG_FILE" 2>&1 &
  BACKEND_PID=$!

  local attempt=0
  while (( attempt < 90 )); do
    if ! kill -0 "$BACKEND_PID" 2>/dev/null; then
      tail -n 40 "$LOG_FILE" >&2 || true
      fail "Backend exited before becoming healthy"
    fi
    if curl -fsS "http://127.0.0.1:8741/api/health" >/dev/null 2>&1; then
      log_ok "Backend is healthy"
      return 0
    fi
    sleep 1
    attempt=$((attempt + 1))
  done
  tail -n 40 "$LOG_FILE" >&2 || true
  fail "Backend did not become healthy within 90 s"
}

if [[ "$TAURI_ONLY" -eq 0 ]]; then
  start_backend
fi

if [[ "$BACKEND_ONLY" -eq 1 ]]; then
  echo "Backend running (Ctrl+C to stop)"
  wait "$BACKEND_PID"
  exit 0
fi

if [[ -f "$HOME/.cargo/env" ]]; then
  # shellcheck disable=SC1091
  source "$HOME/.cargo/env"
fi
log_step "Starting Tauri dev"
echo "If the global hotkey or paste does not work, grant Accessibility in System Settings:"
echo "  System Settings > Privacy & Security > Accessibility (add your terminal or Ground Control)"
(cd "$REPO_ROOT" && pnpm --filter @ground-control/desktop tauri dev)
