# Local Polish, Five-Bar Voice Meter and Settings Stability Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Stop the Settings crash, replace circular voice chrome with a five-bar live meter, make overlay right-click useful in every state, and add a small on-device correction model with tone rewriting that downloads on demand and runs without any API key.

**Architecture:** Keep the Tauri shell, React UI, FastAPI sidecar and isolated speech worker. Add a `groundcontrol.corrections` runtime backed by the already-bundled `llama-cpp-python` and GGUF files. Correction models are catalog entries of type `correction`, stored under the managed models directory and fetched only when chosen. The pipeline prefers local corrections for text modes when enabled and installed; Ask AI, Voice Agent and translation keep using the general LLM provider. The general LLM page becomes optional/advanced and is no longer required for everyday cleanup.

**Tech Stack:** Tauri 2 (Rust), React 19 + TypeScript + Tailwind, FastAPI/Python 3.12, llama.cpp GGUF, PyInstaller, Vitest, pytest, Graphify.

**Research inputs:** `docs/research/detta-and-local-polish.md` and `docs/research/assets/detta/`.

## Global Constraints

- No model ships inside the installer; every correction model is downloaded on demand from a pinned official Hugging Face URL with size and SHA-256 verification.
- No audio playback during verification. The user is wearing headphones for another project.
- Settings must never call AppleEvent/Automation APIs from the sidecar; the crash was `EXC_BAD_ACCESS` inside `AEDeterminePermissionToAutomateTarget` on a background thread.
- Overlay right-click must always give visible feedback, including when no modes are pinned.
- Tone and grammar behavior must be content-safe: a failed or malformed model output falls back to the raw transcript.
- Existing user data, downloaded Phonon model, logs and final app bundle stay intact until replacements are verified.

## Review Focus

- Settings opens repeatedly with no crash and no Automation permission row.
- Five-bar overlay reacts to live VAD probability and shows distinct idle, recording, processing, speaking and done states.
- Local Polish downloads, loads and rewrites text without configuring the LLM page.
- Installer and DMG grow only by the small llama.cpp runtime already present (no model weights).
- Ollama/OpenAI-style providers still work for Ask AI, Voice Agent and translation.

---

### Task 1: Remove the Settings crash

**Files:** `apps/desktop/src-tauri/src/permissions.rs`, `apps/desktop/src-tauri/src/lib.rs`, `apps/desktop/src/hooks/useMacPermissions.ts`, `apps/desktop/src/components/settings/MacPermissionsCard.tsx`, their tests.

- [x] Remove `AEDeterminePermissionToAutomateTarget`, `system_events_access()` and the Automation row from the macOS permission model.
- [x] Keep Microphone, Accessibility, Screen Recording and Post Events rows; update unit tests from five rows to four.
- [x] Rebuild, install and open Settings repeatedly to confirm no crash report is produced.

### Task 2: Five-bar voice meter and right-click overlay

**Files:** `apps/desktop/src/components/voice/VoiceBars.tsx`, `apps/desktop/src/styles/voice-bars.css`, `apps/desktop/src/components/overlay/OverlayIndicator.tsx`, `apps/desktop/src/pages/OverlayMenu.tsx`, `apps/desktop/src/pages/Dashboard.tsx`, `apps/desktop/src-tauri/src/overlay_menu.rs`.

- [x] Replace the overlay circle/logo with five rounded CSS bars driven by live `vad_result` and agent speech levels; idle is static and the capsule is smaller (54×38, window 60×44).
- [x] Reuse the same control on the Dashboard; remove the circular microphone button.
- [x] Map idle (static), recording, processing, thinking, speaking, done and skipped to distinct states; compositor-only transforms, no filters; respect reduced motion.
- [x] Make right-click always open the glass menu; show an empty state with guidance and an **Open Ground Control** action when no modes are pinned.
- [x] Visually verify the installed overlay capsule and Dashboard control; right-click behavior covered by unit tests (15 OverlayMenu tests) and Rust build.

### Task 3: Research Detta, Gluon-2 and model candidates

**Files:** `docs/research/detta-and-local-polish.md`, `docs/research/assets/detta/`.

- [x] Capture Detta's official site assets and OG card; record the visual language (near-black capsules, white bars, neutral glass, lime signal accent).
- [x] Search Hugging Face and GitHub for Gluon-2: no public Fermion Research Gluon-2 model exists; it appears only as Detta's internal polish model in release notes.
- [x] Benchmark official Apache-2.0 candidates across llama.cpp and the already-bundled MLX runtime. Qwen2.5-1.5B 4-bit MLX gives the best quality at ~0.4–0.5s warm; 0.5B MLX is much lighter but erratic on tone with standard prompts.

### Task 4: Add correction models to the on-demand catalog

**Files:** `backend/groundcontrol/models/_types.py`, `_catalog.py`, `_registry.py`, tests.

- [x] Add `ModelType.CORRECTION` and `ENGINE_CORRECTION`.
- [x] Add two pinned entries: `correction-qwen2.5-1.5b` (default, 878 MB MLX snapshot on Apple Silicon; 1.12 GB GGUF on Windows) and `correction-qwen2.5-0.5b` (ultra-light, 288 MB MLX / 491 MB GGUF), Apache-2.0 with pinned revisions and per-file SHA-256.
- [x] Mark the default correction entry with `is_default` alongside Phonon 2.5 English.
- [x] Verify on-demand download, checksum, disk usage and deletion through the API and UI.

### Task 5: Local correction runtime, settings and pipeline routing

**Files:** `backend/groundcontrol/config/settings.py`, `backend/groundcontrol/corrections/`, `backend/groundcontrol/pipeline/_runner.py`, `pipeline/__init__.py`, `backend/groundcontrol/api/routes/corrections.py`, `routes/models.py`, `routes/settings.py`, `api/app.py`, tests.

- [x] Add a `corrections` settings section (`enabled=True`, `model_id=None`, `temperature=0.0`, `max_tokens=192`).
- [x] Implement `LocalCorrectionService` (GGUF) and `MlxCorrectionService` (Apple Silicon) with lazy load, warm-up, dynamic token cap, sanitizer incl. refusal/truncation guards; return `None`/fallback on any failure.
- [x] Route built-in and custom text modes through local corrections when enabled and a model is installed; keep Ask AI, Voice Agent and translation on the general LLM.
- [x] Add `GET /api/corrections/status` and `POST /api/corrections/process` for status and test-panel use.
- [x] Add a background start-up warm task when corrections are enabled and the model is installed.
- [x] Update built-in mode prompts to concise, content-safe instructions used by both local and general engines.

### Task 6: UI - separate Local Polish category and Detta-inspired glass

**Files:** `apps/desktop/src/pages/SpeechModels.tsx`, `Modes.tsx`, `Dashboard.tsx`, `LLMs.tsx`, `types/api.ts`, `services/http.ts`, `styles/globals.css`, `overlay.css`, `voice-bars.css`, tests.

- [x] Models page: add a **Local Polish** section with the two correction model cards (Download / Delete / progress / Default badge).
- [x] Transformations page: add a compact **Smart Corrections** glass card with an on/off switch, model status and a **Get model** shortcut when missing.
- [x] Dashboard footer: show `Polish On/Off/Needs model` instead of `LLM Enabled/Disabled`; show pinned text transformations when Polish is available even if the general LLM is off.
- [x] Update copy on the LLMs page so it is clearly optional and separate from Local Polish.
- [x] Adopt Detta's dark, neutral glass philosophy: deeper graphite glass, crisp white bars with soft glow, restrained borders, lime/white status signals, less saturated cyan/violet wash while keeping the Ground Control pixel-glass brand.

### Task 7: Verification, packaging and cleanup

- [x] Run backend unit tests, frontend typecheck/lint/tests, Rust tests, and targeted correction/pipeline integration tests.
- [x] Rebuild sidecar and app, install `/Applications/Ground Control.app`, and verify Settings, five-bar overlay, right-click menu and model download end to end without audio playback.
- [x] Verify the correction model runs from the frozen sidecar on grammar, professional, friendly, casual and technical prompts; record latency.
- [x] Remove temporary benchmark models, old DMGs/app bundles, stale build directories; keep user data and the installed app.
- [x] Refresh `graphify-out` and update README/CHANGELOG/MACOS docs.
