# Instant Launch, Phonon 2.5 English and Pixel-Glass Brand Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make Ground Control launch with an immediate interface, default to a fast local Phonon 2.5 English model, and ship a distinctive pixel-glass identity that works end to end on macOS.

**Architecture:** Keep the existing Tauri shell, React UI, FastAPI sidecar and isolated speech-worker seams. Start the sidecar in parallel with window construction, remove platform-inapplicable launch probes, run Phonon 2.5 through Fermion's Apple Silicon MLX engine, and keep brand generation as a deterministic asset script feeding one canonical icon set. Third-party dictation apps were reviewed for general interaction concepts only; no source code, strings or artwork were copied into this MIT repository.

**Tech Stack:** Tauri 2 (Rust), React 19 + TypeScript + Tailwind, FastAPI/Python 3.12, Fermion + MLX on Apple Silicon, PyInstaller, Vitest, pytest, Graphify.

**Spec:** User brief in the 2026-12-29 session plus `docs/MACOS.md` and the existing Ground Control architecture rules in `CLAUDE.md`.

## Global Constraints

- macOS default speech model is **Phonon 2.5 English** (`phonon-2.5-en`), English only, with no cloud dependency.
- No bundled model download is required for app launch; model loading remains background work and never blocks `/api/health` or first paint.
- Keep all model/worker/UI boundaries injectable and covered by tests; no new business logic in Rust or React where backend owns it.
- Brand assets are generated from one source and used by app, Dock icon, installer, README and landing page.
- Third-party reference apps are consulted for concepts only; never copy code, strings, artwork or implementation.

## Review Focus

- CUDA probing on macOS must never import CTranslate2 during launch.
- Phonon's first live transcription must not regress after warm-up or crash on MLX 0.33.
- Paste must target the previously focused app after Option/Space is released and must not silently fail when Accessibility/Post Events are unavailable.
- Existing TCC grants and model downloads must survive a rebuild.
- A fresh install with no model must still reach onboarding immediately and download only the selected model.

---

### Task 1: Remove launch critical-path stalls

**Files:**
- Modify: `apps/desktop/src-tauri/tauri.conf.json`, `apps/desktop/src-tauri/tauri.macos.conf.json`, `apps/desktop/src-tauri/src/lib.rs`
- Modify: `backend/groundcontrol/system/gpu.py`, `backend/tests/unit/test_gpu.py`
- Test: `apps/desktop/src-tauri/src/lib.rs`, `backend/tests/unit/test_gpu.py`

**Interfaces:**
- Consumes: Tauri window configs and the existing `run_production_mode` sidecar task.
- Produces: `create: false` window definitions built in `setup` only after the sidecar task is scheduled; `detect_gpu()` returns a cached CPU result on macOS without importing CTranslate2.

- [x] Mark Tauri windows `create: false` and build them from their configs after scheduling the backend task.
- [x] Short-circuit GPU detection on `darwin` and add a regression test proving `_detect_via_ctranslate2` is not called.
- [x] Run Rust tests and measure process launch → first WebSocket against the 3.1 s baseline; normal relaunch is 1.4–2.2 s.

### Task 2: Make Phonon 2.5 English the reliable Apple Silicon default

**Files:**
- Modify: `backend/groundcontrol/models/_catalog.py`, `backend/groundcontrol/speech/_phonon.py`, `backend/groundcontrol/speech/_startup.py`
- Modify: `scripts/macos/setup-phonon-dev.sh`, `scripts/macos/build-workers.sh`, `backend/ground-control-phonon-worker.spec`
- Test: `backend/tests/unit/test_phonon_engine.py`, `backend/tests/integration/test_phonon_worker_real.py`, `backend/tests/unit/test_app_startup.py`

**Interfaces:**
- Consumes: `DEFAULT_SPEECH_MODEL_ID = "phonon-2.5-en"`, catalog entry `phonon-2.5-en`, Fermion's `SpeechModel` protocol.
- Produces: `PhononEngine.load` defaults to `phonon-2.5-en`; `build_worker_env` selects `FERMION_DEVICE=mlx` on Apple Silicon and disables Fermion's incompatible experimental `tdt16` decoder; frozen worker contains MLX runtime and reports `metal/bf16` metadata.

- [x] Wire the engine default to `phonon-2.5-en`; keep `phonon-2` as a legacy selectable model.
- [x] Install and probe Fermion's official MLX runtime; select MLX on `darwin/arm64` and document the decoder compatibility setting.
- [x] Warm a typical 5 s shape so the first real dictation does not pay an MLX compile penalty.
- [x] Update worker setup and PyInstaller collection for `mlx`, `mlx-audio`, `mlx-lm`, `soundfile`, and `sentencepiece`.
- [x] Re-run real-worker integration tests and benchmark first vs second transcription (0.19–0.26 s warm STT).
- [x] Download `phonon-2.5-en`, verify checksums and run the frozen worker against the real fixture (0.09 WER on system voice, 0.00–0.09 across simulator runs).

### Task 3: Harden paste and hotkey verification

**Files:**
- Modify only if verification finds a defect: `backend/groundcontrol/system/_clipboard_macos.py`, `backend/groundcontrol/hotkeys/_pynput.py`, `apps/desktop/src-tauri/src/hotkeys.rs`
- Test: `backend/tests/unit/test_clipboard_macos.py`, `backend/tests/integration/test_phonon_worker_real.py`

**Interfaces:**
- Consumes: native Rust global hotkey (`alt+space` default) → `POST /api/recording/{start,stop}` → recorder → Phonon → clipboard/paste.
- Produces: verified foreground-app paste path; unit tests inject permission checks rather than depending on TCC; any fallback error is surfaced through the existing error event/toast path.

- [x] Isolate the platform permission check in clipboard unit tests so the keyboard adapter is testable without a TCC grant.
- [x] Verify Microphone, Accessibility and Post Events status for the rebuilt app and sidecar; Input Monitoring is optional for Carbon shortcuts.
- [x] Trigger the real Option+Space shortcut from another app and confirm the app starts and stops capture through the native hotkey path. Speaker playback was deliberately stopped after it interfered with headphones; speech accuracy/paste are covered by the internal simulator.
- [x] Fix the stale-grant permission defect and cover clipboard permission injection at the unit seam.

### Task 4: Build the pixel-glass brand and quiet glass UI

**Files:**
- Create: `assets/brand/build_pixel_logo.py`
- Modify: `assets/brand/build_app_assets.py`, `apps/desktop/src/styles/globals.css`, `apps/desktop/tailwind.config.ts`, `apps/desktop/src/lib/assets.ts`
- Modify: `apps/desktop/src/components/layout/Layout.tsx`, `apps/desktop/src/components/layout/Sidebar.tsx`, `apps/desktop/src/pages/Dashboard.tsx`, `apps/desktop/index.html`
- Assets: `assets/brand/ground-control-logo.svg`, `assets/brand/ground-control-mark.svg`, generated PNG/WebP/ICNS/ICO sets

**Interfaces:**
- Consumes: one 32-unit pixel grid and the palette `#050918`, `#07162B`, `#5CE7FF`, `#667CFF`, `#9A6CFF`, `#B9FFF0`.
- Produces: `LOGO_SRC = "/ground-control-logo-256.webp"`, `LOGO_MARK_SRC = "/ground-control-mark.svg"`, all app/installer/landing assets derived from `ground-control-logo-1024.png`.

- [x] Generate the bold pixel B, translucent stepped tile, bevel-lit glass cells and mint signal glint from a deterministic script.
- [x] Derive Tauri, installer, README, desktop and landing assets from the new master.
- [x] Apply the quiet static glass theme, pixel-grid atmosphere, Silkscreen wordmark and glass microphone control.
- [x] Build the final minimal UI and inspect the dashboard plus a live toast to confirm zero layout movement.

### Task 5: Package, install and prove the real macOS flow

**Files:**
- Build outputs: `scripts/macos/build-sidecar.sh`, `scripts/macos/build-workers.sh`, `scripts/macos/build-app.sh`
- Docs: `README.md`, `CHANGELOG.md`, `docs/MACOS.md`
- Verification: `/Applications/Ground Control.app`, `~/Library/Caches/Ground Control/models/speech/phonon-2.5-en`, `~/Library/Logs/Ground Control`

**Interfaces:**
- Consumes: a clean source tree and installed model worker.
- Produces: signed local `.app` + DMG, installed app, persisted model, measured launch timings and a recorded E2E transcript.

- [x] Rebuild sidecar and Phonon worker; run frozen worker smoke with MLX.
- [x] Build Tauri app/DMG, verify signatures, install to `/Applications/Ground Control.app` and launch it.
- [x] Drive onboarding, download Phonon 2.5 English, and verify `GET /api/models` marks it installed/default.
- [x] Verify mic capture start/stop via the real Option+Space event and verify the full voice → VAD → Phonon → clipboard → TextEdit paste path with the silent simulator (no speaker playback).
- [x] Measure launch/model latency and record the result in `CHANGELOG.md`.
- [x] Run backend tests (2192 passed), frontend tests (802 passed), lint/typecheck, Rust tests, Graphify update and final tree audit.

### Task 6: Keep knowledge and documentation current

- [x] Run `graphify update . --force` after the code settles and verify `graphify-out/graph.json`, `graph.html` and `GRAPH_REPORT.md` exist.
- [x] Replace remaining Phonon-2-default wording with Phonon 2.5 English where it describes the product default; keep legacy Phonon-2 mentions only for the optional older model and attribution.
- [x] Record the MLX runtime requirement, decoder compatibility setting, launch timing methodology and verification evidence.

