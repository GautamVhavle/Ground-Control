# Ground Control Performance Pass Implementation Plan

> **For agentic workers:** Execute inline, task by task. Use the narrow test command in each task while developing. Run the complete backend, frontend, Rust and installed-app E2E checks only after every task is implemented.

**Goal:** Reduce perceived and measured latency, idle work, clipboard cost and startup overhead without changing the Tauri, Rust, Python, MLX or Phonon stack.

**Architecture:** Keep process boundaries and model formats. Optimize work inside the hot path, warm caches only when needed, reuse safe computations, add local stage telemetry, and provide a fast targeted test script.

**Tech Stack:** Tauri 2, Rust, React 19, TypeScript, Python 3.12, FastAPI, Phonon 2.5 MLX, Qwen2.5 0.5B MLX.

## Global Constraints

- Do not replace or merge existing runtimes or model formats.
- No sound playback during tests.
- Keep Default dictation instant and tone model unloaded while Default is active.
- Keep the floating overlay non-focusable and clickable on first press.
- Use narrow tests during implementation and full tests only at the end.

## Review Focus

- First tone use must not block Default dictation.
- Clipboard restore must never overwrite something newly copied by the user.
- Prompt caching must fall back cleanly when token boundaries differ.
- VAD fast rejection must never drop audible speech.
- New performance diagnostics must stay local and gated.

### Task 1: End-to-end stage latency and fast dev checks

**Files:** Create `scripts/macos/dev-check.sh`, `scripts/macos/perf-smoke.py`; modify `backend/groundcontrol/api/system.py`.

- [x] Add `/api/system/simulate` mode/sequence support and stage report fields.
- [x] Add a local benchmark script that warms once, then reports first/warm stages and correction latencies.
- [x] Add a targeted test selector script for hotkeys, corrections, clipboard, frontend slices and Rust.
- [x] Verify script syntax and correction tests.

### Task 2: Hotkey responsiveness and safe pre-warm

**Files:** Modify `apps/desktop/src-tauri/src/hotkeys.rs`.

- [x] Lower the disambiguation window from 28 ms to 20 ms.
- [x] Raise the event-tap thread to user-interactive QoS on macOS.
- [x] Keep the prewarmed HTTP client and pass-through semantics.
- [x] Run only `cargo test hotkeys`.

### Task 3: MLX prompt-prefix cache

**Files:** Modify `backend/groundcontrol_phonon_worker/mlx_polish.py`.

- [x] Detect the static built-in prompt prefix before the final transcript.
- [x] Prefill and retain one prompt KV cache per active built-in prompt.
- [x] Deep-copy it per rewrite so generations do not corrupt the cached prefix.
- [x] Fall back to the existing full-prompt path whenever token boundaries differ.
- [x] Run pure helper tests and a direct isolated MLX benchmark.

### Task 4: Adaptive clipboard snapshot and faster restore

**Files:** Modify `backend/groundcontrol/system/_clipboard_macos.py`, `backend/groundcontrol/pipeline/_runner.py`.

- [x] Cache the last restored clipboard snapshot by `NSPasteboard.changeCount`.
- [x] Reuse that snapshot only while the pasteboard has not changed externally.
- [x] Lower the post-paste restore delay from 350 ms to 180 ms.
- [x] Run only clipboard and pipeline tests.

### Task 5: Zero-work silent VAD and renderer trimming

**Files:** Modify `backend/groundcontrol/pipeline/_runner.py`, `apps/desktop/src/overlay.tsx`, `apps/desktop/src/overlay-menu.tsx`.

- [x] Reject silent audio with RMS before loading/running Silero VAD.
- [x] Keep Silero for all non-silent audio.
- [x] Remove unused Framer Motion wrappers from the overlay and overlay-menu entries.
- [x] Run targeted VAD/pipeline tests and overlay tests.

### Task 6: Package and release cleanup

**Files:** Inspect `backend/ground-control-backend.spec`, compiled bundle and frontend assets.

- [x] Remove only verified-unused collected files or wrappers.
- [x] Keep Whisper, VAD, screenshots, llama.cpp and Voice Agent capabilities intact.
- [x] Record measured app/DMG sizes.

### Task 7: Final verification and installed-app E2E

- [x] Run all backend tests, all frontend tests, all Rust tests and lint/typecheck.
- [x] Rebuild sidecar and app, install, and verify cold launch.
- [x] Verify first/second/third simulated dictation without speaker playback.
- [x] Verify tone rewrite latency and output guard.
- [x] Verify floating drag exactness and no focus stealing.
- [x] Refresh Graphify, update docs/changelog, clean temporary build caches.
