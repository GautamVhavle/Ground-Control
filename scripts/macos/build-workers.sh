#!/usr/bin/env bash
# Builds the frozen macOS workers with PyInstaller and stages them for Tauri.
#
#   * Voice worker  (Kokoro TTS + espeak-ng) built from .venv, licences copied, smoke-tested.
#   * Phonon worker (MLX/fermion on Apple Silicon) built from .venv-phonon, smoke-tested.
#   * TinyASR worker (Rust SIMD CPU + ctypes) built from .venv and the pinned native dylib.
#
# Usage: scripts/macos/build-workers.sh [--voice-only|--phonon-only|--tinyasr-only] [--clean] [--skip-smoke]
# --skip-smoke is used by tagged releases so model weights are never fetched during packaging.
set -euo pipefail
# shellcheck source=scripts/macos/lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

BUILD_VOICE=1
BUILD_PHONON=1
BUILD_TINYASR=1
CLEAN=0
SKIP_SMOKE=0
for arg in "$@"; do
  case "$arg" in
    --voice-only) BUILD_PHONON=0; BUILD_TINYASR=0 ;;
    --phonon-only) BUILD_VOICE=0; BUILD_TINYASR=0 ;;
    --tinyasr-only) BUILD_VOICE=0; BUILD_PHONON=0 ;;
    --clean) CLEAN=1 ;;
    --skip-smoke) SKIP_SMOKE=1 ;;
    -h|--help)
      echo "Usage: scripts/macos/build-workers.sh [--voice-only|--phonon-only|--tinyasr-only] [--clean] [--skip-smoke]"
      exit 0
      ;;
    *) fail "Unknown argument: $arg" ;;
  esac
done

PYI_ARGS=(--noconfirm)
if [[ "$CLEAN" -eq 1 ]]; then
  PYI_ARGS+=(--clean)
fi

BUNDLED="$BACKEND_DIR/_bundled_models"

# ---------------------------------------------------------------------------
# Voice worker
# ---------------------------------------------------------------------------

build_voice_worker() {
  log_step "Building the Voice worker (Kokoro TTS)"
  [[ -x "$VENV_PYTHON" ]] || fail ".venv not found"
  "$VENV_PYTHON" - <<'PY' || fail "The .venv lacks the voice extra or PyInstaller"
import importlib
for mod in ("kokoro_onnx", "espeakng_loader", "phonemizer", "onnxruntime", "sounddevice", "PyInstaller"):
    importlib.import_module(mod)
PY

  if [[ "$CLEAN" -eq 1 ]]; then
    rm -rf "$BACKEND_DIR/build/ground-control-voice-worker" "$BACKEND_DIR/dist/ground-control-voice-worker"
  fi
  local log_file="$BACKEND_DIR/build/ground-control-voice-worker-pyinstaller.log"
  mkdir -p "$BACKEND_DIR/build"
  log_step "Running PyInstaller (ground-control-voice-worker.spec)"
  (
    cd "$BACKEND_DIR"
    "$VENV_PYTHON" -m PyInstaller "${PYI_ARGS[@]}" ground-control-voice-worker.spec >"$log_file" 2>&1
  ) || {
    tail -n 40 "$log_file" >&2 || true
    fail "PyInstaller failed for the Voice worker (log: $log_file)"
  }

  local dist_dir="$BACKEND_DIR/dist/ground-control-voice-worker"
  local frozen="$dist_dir/ground-control-voice-worker"
  [[ -f "$frozen" ]] || fail "PyInstaller did not produce $frozen"
  log_ok "Voice worker built ($(folder_size_mb "$dist_dir") MB)"

  log_step "Adding Voice worker licences"
  local license_source="$REPO_ROOT/licenses/voice-worker"
  [[ -d "$license_source" ]] || fail "Licence folder not found: $license_source"
  local file
  for file in "$license_source"/*; do
    cp -f "$file" "$dist_dir/"
  done
  mkdir -p "$dist_dir/licenses"
  "$VENV_PYTHON" - "$dist_dir/licenses" <<'PY' || true
import importlib.metadata as m
import shutil
import sys
from pathlib import Path

dest = Path(sys.argv[1])
packages = ["kokoro-onnx", "espeakng-loader", "phonemizer", "onnxruntime", "sounddevice", "numpy", "loguru"]
copied = 0
for name in packages:
    try:
        dist = m.distribution(name)
    except m.PackageNotFoundError:
        continue
    for f in dist.files or []:
        if "licen" in f.name.lower() or "copying" in f.name.lower():
            source = Path(dist.locate_file(f))
            if source.is_file():
                shutil.copyfile(source, dest / f"{name}-{source.name}")
                copied += 1
print(f"Copied {copied} package licence files")
sys.exit(0 if copied > 0 else 1)
PY
  for required in GPL-3.0.txt SOURCE-OFFER.txt NOTICE.txt; do
    require_file "$dist_dir/$required"
  done
  log_ok "Licence texts staged"

  if [[ "$SKIP_SMOKE" -eq 0 ]]; then
    local model_dir="$BUNDLED/kokoro-82m"
    if [[ ! -f "$model_dir/model_q8f16.onnx" || ! -f "$model_dir/voices-v1.0.bin" ]]; then
      bash "$MACOS_SCRIPT_DIR/fetch-kokoro-model.sh"
    fi
    local count
    count="$(verify_sha256sums "$model_dir")"
    log_ok "Kokoro-82M verified ($count files)"
    log_step "Smoke-testing the frozen Voice worker"
    local err_log="$BACKEND_DIR/build/ground-control-voice-worker-smoke.err.log"
    set +e
    "$VENV_PYTHON" - "$frozen" "$model_dir/model_q8f16.onnx" "$model_dir/voices-v1.0.bin" "$err_log" <<'PY'
import json
import os
import signal
import subprocess
import sys
import time

from groundcontrol_ipc import read_frame, write_frame

exe, model_path, voices_path, err_path = sys.argv[1:5]
events = []
started = time.perf_counter()
with open(err_path, "wb") as err:
    proc = subprocess.Popen(
        [exe, "--null-audio"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=err,
        env=dict(os.environ, PYTHONIOENCODING="utf-8", GROUNDCONTROL_WORKER_LOG_LEVEL="INFO"),
        start_new_session=True,
    )
    try:
        def wait_for(name: str, limit: float = 120.0) -> dict:
            deadline = time.perf_counter() + limit
            while time.perf_counter() < deadline:
                header, _ = read_frame(proc.stdout)
                events.append(header.get("event"))
                if header.get("event") == "error":
                    sys.exit("worker error: %s" % json.dumps(header))
                if header.get("event") == name:
                    return header
            sys.exit("timed out waiting for %s" % name)

        write_frame(proc.stdin, {"op": "hello"})
        hello = wait_for("hello")
        write_frame(
            proc.stdin,
            {
                "op": "load",
                "model_path": model_path,
                "voices_path": voices_path,
                "threads": 0,
                "graph_opt": "basic",
            },
        )
        wait_for("ready")
        write_frame(
            proc.stdin,
            {
                "op": "speak",
                "utterance_id": "smoke",
                "seq": 0,
                "text": "Hello from the frozen voice worker.",
                "voice": "af_heart",
                "speed": 1.0,
                "lang": "en-us",
                "final": True,
            },
        )
        wait_for("chunk_synthesized")
        finished = wait_for("utterance_finished")
        write_frame(proc.stdin, {"op": "shutdown"})
        exit_code = proc.wait(timeout=15)
    finally:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
if finished.get("interrupted"):
    sys.exit("utterance was interrupted")
print("hello: protocol %s, worker %s" % (hello.get("protocol"), hello.get("worker_version")))
print(
    "smoke: events %s, exit code %s, %.1f s"
    % (",".join(dict.fromkeys(events)), exit_code, time.perf_counter() - started)
)
sys.exit(0 if exit_code == 0 else 1)
PY
    smoke_status=$?
    set -e
    if [[ "$smoke_status" -ne 0 ]]; then
      if [[ -f "$err_log" ]]; then tail -n 30 "$err_log" >&2 || true; fi
      fail "Frozen Voice worker smoke test failed (log: $err_log)"
    fi
    log_ok "Frozen Voice worker smoke test passed"
  fi

  log_step "Staging Voice worker into apps/desktop/src-tauri/voice-worker"
  local output_dir="$TAURI_DIR/voice-worker"
  rm -rf "$output_dir"
  cp -R "$dist_dir" "$output_dir"
  log_ok "Voice worker staged ($(folder_size_mb "$output_dir") MB)"
}

# ---------------------------------------------------------------------------
# Phonon worker
# ---------------------------------------------------------------------------

build_phonon_worker() {
  log_step "Building the Phonon worker (MLX + fermion)"
  [[ -x "$PHONON_VENV_PYTHON" ]] || fail ".venv-phonon not found. Run scripts/macos/setup-phonon-dev.sh first"
  command -v uv >/dev/null || fail "uv is required to refresh the Phonon venv package metadata"
  uv pip install --python "$PHONON_VENV_PYTHON" --no-deps -e "$BACKEND_DIR" >/dev/null
  "$PHONON_VENV_PYTHON" - <<'PY' || fail ".venv-phonon lacks fermion-research/PyInstaller"
import importlib
for mod in ("torch", "fermion", "PyInstaller"):
    importlib.import_module(mod)
PY
  "$PHONON_VENV_PYTHON" - <<'PY' || fail ".venv-phonon lacks Fermion's Apple Silicon MLX runtime (run scripts/macos/setup-phonon-dev.sh)"
import importlib
for mod in ("mlx", "mlx_audio", "mlx_lm", "soundfile", "scipy"):
    importlib.import_module(mod)
PY

  if [[ "$CLEAN" -eq 1 ]]; then
    rm -rf "$BACKEND_DIR/build/ground-control-phonon-worker" "$BACKEND_DIR/dist/ground-control-phonon-worker"
  fi
  local log_file="$BACKEND_DIR/build/ground-control-phonon-worker-pyinstaller.log"
  mkdir -p "$BACKEND_DIR/build"
  log_step "Running PyInstaller (ground-control-phonon-worker.spec)"
  (
    cd "$BACKEND_DIR"
    "$PHONON_VENV_PYTHON" -m PyInstaller "${PYI_ARGS[@]}" ground-control-phonon-worker.spec >"$log_file" 2>&1
  ) || {
    tail -n 40 "$log_file" >&2 || true
    fail "PyInstaller failed for the Phonon worker (log: $log_file)"
  }

  local dist_dir="$BACKEND_DIR/dist/ground-control-phonon-worker"
  local frozen="$dist_dir/ground-control-phonon-worker"
  [[ -f "$frozen" ]] || fail "PyInstaller did not produce $frozen"
  log_ok "Phonon worker built ($(folder_size_mb "$dist_dir") MB)"

  if [[ "$SKIP_SMOKE" -eq 0 ]]; then
    local model_dir="$BUNDLED/phonon-2"
    if [[ ! -f "$model_dir/model.fermion" ]]; then
      bash "$MACOS_SCRIPT_DIR/fetch-phonon-model.sh"
    fi
    local count
    count="$(verify_sha256sums "$model_dir")"
    log_ok "Phonon smoke model verified ($count files)"
    log_step "Smoke-testing the frozen Phonon worker"
    local fixture_wav="$BACKEND_DIR/tests/fixtures/audio/en_dictation_5s.wav"
    require_file "$fixture_wav"
    require_file "${fixture_wav%.wav}.txt"
    local err_log="$BACKEND_DIR/build/ground-control-phonon-worker-smoke.err.log"
    local cache_dir
    cache_dir="$(mktemp -d "${TMPDIR:-/tmp}/ground-control-phonon-cache.XXXXXX")"
    local smoke_device="cpu"
    if [[ "$(uname -sm)" == "Darwin arm64" ]]; then
      smoke_device="mlx"
    fi
    set +e
    PYTHONPATH="$BACKEND_DIR${PYTHONPATH:+:$PYTHONPATH}" "$PHONON_VENV_PYTHON" - \
      "$frozen" "$model_dir" "$fixture_wav" "$cache_dir" "$err_log" 0.15 "$smoke_device" <<'PY'
import json
import os
import re
import signal
import subprocess
import sys
import time
import wave

import numpy as np

from groundcontrol_phonon_worker.protocol import encode_audio, read_frame, write_frame

exe, model_dir, wav_path, cache_dir, err_path, max_wer, smoke_device = sys.argv[1:8]
threads = 4


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def wer(ref: str, hyp: str) -> float:
    r, h = words(ref), words(hyp)
    prev = list(range(len(h) + 1))
    for i, rw in enumerate(r, 1):
        cur = [i]
        for j, hw in enumerate(h, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (rw != hw)))
        prev = cur
    return prev[-1] / max(len(r), 1)


env = dict(os.environ)
env.update(
    FERMION_DEVICE=smoke_device,
    FERMION_CPU_THREADS=str(threads),
    FERMION_CACHE_DIR=cache_dir,
    FERMION_P2_PLANE_CACHE="0",
    HF_HUB_OFFLINE="1",
    PYTHONIOENCODING="utf-8",
)
with wave.open(wav_path, "rb") as handle:
    if handle.getframerate() != 16000 or handle.getnchannels() != 1:
        sys.exit("fixture must be 16 kHz mono")
    pcm = np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2")
audio = pcm.astype(np.float32) / 32768.0
with open(wav_path[:-4] + ".txt", encoding="utf-8") as handle:
    reference = handle.read()

started = time.perf_counter()
with open(err_path, "wb") as err:
    proc = subprocess.Popen(
        [exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, env=env, start_new_session=True
    )
    try:
        write_frame(proc.stdin, {"op": "hello"})
        hello, _ = read_frame(proc.stdout)
        write_frame(proc.stdin, {"op": "load", "model_dir": model_dir, "threads": threads})
        load, _ = read_frame(proc.stdout)
        if not load.get("ok"):
            sys.exit("load failed: %s" % json.dumps(load.get("error")))
        write_frame(
            proc.stdin,
            {
                "op": "transcribe",
                "request_id": "smoke",
                "sample_rate": 16000,
                "samples": int(audio.size),
            },
            encode_audio(audio),
        )
        reply, _ = read_frame(proc.stdout)
        write_frame(proc.stdin, {"op": "shutdown"})
        read_frame(proc.stdout)
        exit_code = proc.wait(timeout=10)
    finally:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
if not reply.get("ok"):
    sys.exit("transcribe failed: %s" % json.dumps(reply.get("error")))
score = wer(reference, str(reply["text"]))
print("hello: worker %s, fermion %s" % (hello.get("worker_version"), hello.get("fermion_version")))
print(
    "smoke: WER %.4f (max %s), exit code %s, %.1f s"
    % (score, max_wer, exit_code, time.perf_counter() - started)
)
sys.exit(0 if score <= float(max_wer) and exit_code == 0 else 1)
PY
    smoke_status=$?
    set -e
    if [[ "$smoke_status" -ne 0 ]]; then
      if [[ -f "$err_log" ]]; then tail -n 30 "$err_log" >&2 || true; fi
      rm -rf "$cache_dir"
      fail "Frozen Phonon worker smoke test failed (log: $err_log)"
    fi
    rm -rf "$cache_dir"
    log_ok "Frozen Phonon worker smoke test passed"
  fi

  log_step "Staging Phonon worker into apps/desktop/src-tauri/phonon-worker"
  local output_dir="$TAURI_DIR/phonon-worker"
  rm -rf "$output_dir"
  cp -R "$dist_dir" "$output_dir"
  log_ok "Phonon worker staged ($(folder_size_mb "$output_dir") MB)"
}

# ---------------------------------------------------------------------------
# TinyASR worker
# ---------------------------------------------------------------------------

build_tinyasr_worker() {
  log_step "Building the TinyASR worker (Rust SIMD CPU)"
  [[ -x "$VENV_PYTHON" ]] || fail ".venv not found"
  command -v uv >/dev/null || fail "uv is required to refresh the TinyASR venv package metadata"
  uv pip install --python "$VENV_PYTHON" --no-deps -e "$BACKEND_DIR" >/dev/null
  "$VENV_PYTHON" -c 'import PyInstaller' || fail "The .venv lacks PyInstaller"
  bash "$MACOS_SCRIPT_DIR/build-tinyasr.sh"

  if [[ "$CLEAN" -eq 1 ]]; then
    rm -rf "$BACKEND_DIR/build/ground-control-tinyasr-worker" "$BACKEND_DIR/dist/ground-control-tinyasr-worker"
  fi
  local log_file="$BACKEND_DIR/build/ground-control-tinyasr-worker-pyinstaller.log"
  mkdir -p "$BACKEND_DIR/build"
  log_step "Running PyInstaller (ground-control-tinyasr-worker.spec)"
  (
    cd "$BACKEND_DIR"
    "$VENV_PYTHON" -m PyInstaller "${PYI_ARGS[@]}" ground-control-tinyasr-worker.spec >"$log_file" 2>&1
  ) || {
    tail -n 40 "$log_file" >&2 || true
    fail "PyInstaller failed for the TinyASR worker (log: $log_file)"
  }

  local dist_dir="$BACKEND_DIR/dist/ground-control-tinyasr-worker"
  local frozen="$dist_dir/ground-control-tinyasr-worker"
  [[ -x "$frozen" ]] || fail "PyInstaller did not produce $frozen"
  cp "$REPO_ROOT/licenses/tinyasr/LICENSE" "$dist_dir/tinyasr-LICENSE.txt"
  log_ok "TinyASR worker built ($(folder_size_mb "$dist_dir") MB)"

  if [[ "$SKIP_SMOKE" -eq 0 && -n "${GROUNDCONTROL_TINYASR_SMOKE_MODEL_DIR:-}" ]]; then
    log_step "Smoke-testing the frozen TinyASR worker"
    local fixture_wav="$BACKEND_DIR/tests/fixtures/audio/en_dictation_5s.wav"
    require_file "$fixture_wav"
    if ! "$VENV_PYTHON" - "$frozen" "$GROUNDCONTROL_TINYASR_SMOKE_MODEL_DIR" "$fixture_wav" <<'PY'
import os
import signal
import subprocess
import sys
import time
import wave

import numpy as np

from groundcontrol_phonon_worker.protocol import encode_audio, read_frame, write_frame

exe, model_dir, wav_path = sys.argv[1:4]
with wave.open(wav_path, "rb") as handle:
    audio = np.frombuffer(handle.readframes(handle.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
env = dict(os.environ, GROUNDCONTROL_WORKER_LOG_LEVEL="ERROR")
proc = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, start_new_session=True)
try:
    write_frame(proc.stdin, {"op": "hello"})
    hello, _ = read_frame(proc.stdout)
    write_frame(proc.stdin, {"op": "load", "model_dir": model_dir, "threads": 4})
    load, _ = read_frame(proc.stdout)
    if load.get("ok") is not True:
        sys.exit("load failed: %r" % (load,))
    started = time.perf_counter()
    write_frame(proc.stdin, {"op": "transcribe", "request_id": "smoke", "sample_rate": 16000, "samples": len(audio), "language": "en"}, encode_audio(audio))
    reply, _ = read_frame(proc.stdout)
    elapsed = time.perf_counter() - started
    if reply.get("ok") is not True:
        sys.exit("transcribe failed: %r" % (reply,))
    text = str(reply.get("text", ""))
    if "quarterly report" not in text.lower():
        sys.exit("unexpected transcript: %s" % text)
    write_frame(proc.stdin, {"op": "shutdown"})
    read_frame(proc.stdout)
    proc.wait(timeout=10)
    print("smoke: worker %s, %.3f s, %s" % (hello.get("worker_version"), elapsed, text))
finally:
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
PY
    then
      fail "Frozen TinyASR worker smoke test failed"
    fi
    log_ok "Frozen TinyASR worker smoke test passed"
  fi

  log_step "Staging TinyASR worker into apps/desktop/src-tauri/tinyasr-worker"
  local output_dir="$TAURI_DIR/tinyasr-worker"
  rm -rf "$output_dir"
  cp -R "$dist_dir" "$output_dir"
  log_ok "TinyASR worker staged ($(folder_size_mb "$output_dir") MB)"
}

[[ "$BUILD_VOICE" -eq 1 ]] && build_voice_worker
[[ "$BUILD_PHONON" -eq 1 ]] && build_phonon_worker
[[ "$BUILD_TINYASR" -eq 1 ]] && build_tinyasr_worker
echo
echo "Worker build complete."
