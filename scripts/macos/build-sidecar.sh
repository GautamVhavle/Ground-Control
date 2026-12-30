#!/usr/bin/env bash
# Builds the Ground Control Python sidecar with PyInstaller for macOS and stages it for Tauri.
#
# Steps: verify the toolchain, run backend/ground-control-backend.spec,
# copy the executable to apps/desktop/src-tauri/binaries/ground-control-backend-<triple>,
# copy _internal next to it, check torch/GPL isolation and ad-hoc sign Mach-O files.
# Speech and voice models are not bundled; the app downloads them on demand.
set -euo pipefail
# shellcheck source=scripts/macos/lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

CLEAN=0
SKIP_SMOKE=0
for arg in "$@"; do
  case "$arg" in
    --skip-models) ;;  # deprecated no-op: models are downloaded on demand
    --clean) CLEAN=1 ;;
    --skip-smoke) SKIP_SMOKE=1 ;;
    -h|--help)
      echo "Usage: scripts/macos/build-sidecar.sh [--clean] [--skip-smoke]"
      exit 0
      ;;
    *) fail "Unknown argument: $arg" ;;
  esac
done

log_step "Checking the macOS sidecar toolchain"
[[ -x "$VENV_PYTHON" ]] || fail ".venv not found. Create it from backend/ with: uv sync --extra all --extra dev --extra packaging"
command -v xcode-select >/dev/null || fail "Xcode Command Line Tools are required"
"$VENV_PYTHON" - <<'PY' || fail "The .venv is missing sidecar build packages (run: uv pip install -e 'backend[all,dev,packaging]')"
import importlib
for mod in ("PyInstaller", "ctranslate2", "faster_whisper", "onnxruntime", "sounddevice", "pynput", "psutil"):
    importlib.import_module(mod)
print("Python build packages OK")
PY
log_ok "Toolchain ready"

PYI_ARGS=(--noconfirm)
if [[ "$CLEAN" -eq 1 ]]; then
  log_step "Cleaning previous PyInstaller output"
  rm -rf "$BACKEND_DIR/build/ground-control-backend" "$BACKEND_DIR/dist/ground-control-backend"
  PYI_ARGS+=(--clean)
fi

log_step "Running PyInstaller (backend/ground-control-backend.spec)"
LOG_FILE="$BACKEND_DIR/build/ground-control-backend-pyinstaller.log"
mkdir -p "$BACKEND_DIR/build"
(
  cd "$BACKEND_DIR"
  "$VENV_PYTHON" -m PyInstaller "${PYI_ARGS[@]}" ground-control-backend.spec >"$LOG_FILE" 2>&1
) || {
  tail -n 40 "$LOG_FILE" >&2 || true
  fail "PyInstaller failed (log: $LOG_FILE)"
}
log_ok "PyInstaller finished"

DIST_DIR="$BACKEND_DIR/dist/ground-control-backend"
BUILT_BIN="$DIST_DIR/ground-control-backend"
BUILT_INTERNAL="$DIST_DIR/_internal"
[[ -f "$BUILT_BIN" ]] || fail "PyInstaller did not produce $BUILT_BIN"
[[ -d "$BUILT_INTERNAL" ]] || fail "PyInstaller did not produce $BUILT_INTERNAL"
if ! find "$BUILT_INTERNAL" -maxdepth 1 -name 'libpython*.dylib' | grep -q .; then
  fail "PyInstaller output is missing libpython in _internal. Rebuild .venv with uv-managed Python 3.12: uv venv --clear .venv --python 3.12 --managed-python"
fi

if [[ "$SKIP_SMOKE" -eq 0 ]]; then
  log_step "Smoke-testing the frozen sidecar (health, system info, permissions)"
  set +e
  "$VENV_PYTHON" - "$BUILT_BIN" "$BACKEND_DIR/build/ground-control-backend-smoke.log" <<'PY'
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request

binary, log_path = sys.argv[1], sys.argv[2]
tmp = tempfile.mkdtemp(prefix="ground-control-sidecar-smoke.")
env = dict(
    os.environ,
    GROUNDCONTROL_LOCAL_APPDATA_DIR=os.path.join(tmp, "local"),
    GROUNDCONTROL_ROAMING_APPDATA_DIR=os.path.join(tmp, "roaming"),
)
with open(log_path, "wb") as log:
    # Own session so the whole process tree (workers included) can be stopped together.
    proc = subprocess.Popen(
        [binary], env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True
    )
    try:
        healthy = False
        for _ in range(90):
            if proc.poll() is not None:
                break
            try:
                with urllib.request.urlopen("http://127.0.0.1:8741/api/health", timeout=1) as response:
                    if response.status == 200:
                        healthy = True
                        break
            except Exception:
                time.sleep(1)
        if not healthy:
            sys.exit("frozen sidecar did not become healthy")
        with urllib.request.urlopen("http://127.0.0.1:8741/api/system/info", timeout=5) as response:
            info = json.loads(response.read())
        with urllib.request.urlopen("http://127.0.0.1:8741/api/system/permissions", timeout=5) as response:
            permissions = json.loads(response.read())
        print("platform: %s %s (%s)" % (info["platform"]["os_name"], info["platform"]["os_version"], info["platform"]["processor"]))
        print("permissions endpoint: platform=%s" % permissions["platform"])
        if info["platform"]["os_name"] != "macOS":
            sys.exit("unexpected os_name: %s" % info["platform"]["os_name"])
        # A frozen POSIX sidecar must never start a multiprocessing resource tracker: the
        # tracker would re-execute the sidecar binary and start a second backend instance.
        children = subprocess.run(["pgrep", "-P", str(proc.pid)], capture_output=True, text=True).stdout.split()
        for child in children:
            command = subprocess.run(["ps", "-o", "command=", "-p", child], capture_output=True, text=True).stdout
            if "multiprocessing" in command:
                sys.exit("sidecar spawned a multiprocessing helper: %s" % command.strip())
    finally:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            sys.exit("sidecar did not exit gracefully after SIGTERM")
        if os.path.exists(os.path.join(tmp, "local", "groundcontrol.lock")):
            sys.exit("sidecar did not release its instance lock on shutdown")
        shutil.rmtree(tmp, ignore_errors=True)
PY
  smoke_status=$?
  set -e
  if [[ "$smoke_status" -ne 0 ]]; then
    tail -n 40 "$BACKEND_DIR/build/ground-control-backend-smoke.log" >&2 || true
    fail "Frozen sidecar smoke test failed"
  fi
  log_ok "Frozen sidecar smoke test passed"
fi

log_step "Staging sidecar into apps/desktop/src-tauri"
BINARIES_DIR="$TAURI_DIR/binaries"
SIDECAR_DEST="$BINARIES_DIR/ground-control-backend-$TARGET_TRIPLE"
INTERNAL_DEST="$TAURI_DIR/_internal"
mkdir -p "$BINARIES_DIR"
cp -f "$BUILT_BIN" "$SIDECAR_DEST"
chmod +x "$SIDECAR_DEST"
rm -rf "$INTERNAL_DEST"
cp -R "$BUILT_INTERNAL" "$INTERNAL_DEST"
log_ok "Copied sidecar -> $SIDECAR_DEST ($(folder_size_mb "$SIDECAR_DEST") MB)"
log_ok "Copied _internal -> $INTERNAL_DEST ($(folder_size_mb "$INTERNAL_DEST") MB)"

if [[ -d "$INTERNAL_DEST/torch" ]]; then
  fail "torch found in the main sidecar _internal; it must stay in the Phonon worker"
fi
if find "$INTERNAL_DEST" -maxdepth 3 \( -name 'kokoro_onnx*' -o -name 'phonemizer*' -o -name 'espeakng_loader*' -o -name 'libespeak-ng*' \) | grep -q .; then
  fail "Voice-worker components found in the main sidecar _internal"
fi
log_ok "Isolation checks passed (no torch, no GPL voice stack)"

log_step "Ad-hoc signing sidecar binaries"
ensure_ad_hoc_signature "$SIDECAR_DEST"
ensure_tree_signed "$INTERNAL_DEST"
log_ok "Sidecar signed for Apple Silicon"

echo
echo "Sidecar binary: $SIDECAR_DEST ($(folder_size_mb "$SIDECAR_DEST") MB)"
echo "Build complete."
