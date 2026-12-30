# Dictation Reliability, Single-Page Settings, and Apple Intelligence Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make hold-Option dictation stop reliably, recover the dashboard from every hotkey or backend failure, make every visible macOS setting functional, consolidate Settings into one page, and present Apple Foundation Models honestly as the official on-device Apple Intelligence engine.

**Architecture:** The Tauri shell keeps hotkey ownership and gives recording calls a bounded timeout plus structured errors. The Python capture engine never blocks the hotkey release on a wedged PortAudio close. React reconciles optimistic hotkey intents with WebSocket truth and a backend status read. The Models page reports engine state separately from installed models. Settings becomes one semantic scroll page with no tabs or redundant controls.

**Tech Stack:** Tauri 2, Rust, React, Zustand, FastAPI, PortAudio through sounddevice, Phonon 2.5, MLX, FoundationModels.

## Global Constraints

- macOS first. No Windows-only validation is required for this pass.
- Never block the hotkey release on a wedged audio close.
- Every visible Settings control must map to a live backend or Tauri effect on macOS.
- Apple integration uses the official name **Apple Foundation Models** and the native `FoundationModels` framework.
- Siri is integrated through App Intents; it is not a public chat-model API.
- No em dashes in app, docs, or README.
- Preserve existing history, models, settings, and permissions.

## Review Focus

- PortAudio `stop()` or `abort()` blocks: recording still transitions to stopped and transcription proceeds with the captured buffer.
- Start or stop HTTP fails: the user gets the real failure category and the dashboard never stays in Recording.
- A fast Option release happens immediately after arming: recording starts and stops without duplicate or stale events.
- The transcript contains a spoken time correction such as “seven … not seven … actually … eight”: deterministic cleanup resolves it without an LLM.
- A model engine has no installed model: the UI says Supported or Unavailable and never displays a green active-looking state.
- Settings contains no Auto-copy or macOS Paste delay control because those have no independent effect in the current Mac pipeline.
- Apple Intelligence is disabled or the Mac is ineligible: Apple Foundation Models stays unavailable and Qwen remains selectable.

## Task 1: Non-blocking microphone stop and real hotkey errors

**Files:**
- Modify: `backend/groundcontrol/audio/_capture.py`
- Test: `backend/tests/unit/test_audio_capture.py`
- Modify: `apps/desktop/src-tauri/src/hotkeys.rs`
- Modify: `apps/desktop/src-tauri/src/lib.rs`
- Test: Rust hotkey tests

- [ ] Add a backend regression where both `stream.stop()` and `stream.abort()` block, and assert `engine.stop()` returns quickly.
- [ ] Detach the blocked stream, run abort in a daemon worker, and return after the close deadline.
- [ ] Give recording POSTs an 8 second timeout and emit structured action-specific shortcut errors.
- [ ] Send `recording-intent` to the main window as well as the overlay.
- [ ] Run focused audio and Rust tests.

## Task 2: Frontend recording state reconciliation and Dashboard polish

**Files:**
- Modify: `apps/desktop/src/stores/recording.ts`
- Modify: `apps/desktop/src/hooks/useDesktopEvents.ts`
- Modify: `apps/desktop/src/pages/Dashboard.tsx`
- Test: `apps/desktop/src/test/stores/recording.test.ts`
- Test: `apps/desktop/src/test/hooks/useDesktopEvents.test.ts`
- Test: `apps/desktop/src/test/pages/Dashboard.test.tsx`

- [ ] Listen to `recording-intent` and update Recording, Processing, and Ready immediately.
- [ ] On `shortcut-error`, clear optimistic state, show the structured message, and reconcile against `/api/recording/status`.
- [ ] Add a short completed state with `VoiceBars` done animation and a visible transcript plus Copy action.
- [ ] Show a welcome/ready empty state that explains Hold Option without looking stuck.
- [ ] Test start failure, stop failure, stuck-state recovery, and completion state.

## Task 3: Deterministic self-correction quality tests

**Files:**
- Modify: `backend/groundcontrol/corrections/_prompts.py`
- Test: `backend/tests/unit/test_local_corrections.py`

- [ ] Add real captured transcript fixtures, including the seven-to-eight time correction from the user log.
- [ ] Resolve conservative numeric time restatements and drop filler correction sentences.
- [ ] Preserve unrelated sentences and ambiguous corrections.
- [ ] Re-run simulation and deterministic cleanup latency checks.

## Task 4: Honest engine overview on Models

**Files:**
- Modify: `apps/desktop/src/pages/SpeechModels.tsx`
- Test: `apps/desktop/src/test/pages/SpeechModels.test.tsx`

- [ ] Replace large green-dot engine cards with compact status pills labeled Installed, Supported, or Unavailable.
- [ ] Mark an engine Installed only when a model for it is installed, or Apple Foundation Models is available.
- [ ] Keep accepted formats as quiet supporting text instead of primary content.
- [ ] Add tests for installed, supported-not-installed, and unavailable engines.

## Task 5: Single-page Settings with only functional macOS controls

**Files:**
- Modify: `apps/desktop/src/pages/Settings.tsx`
- Modify: `apps/desktop/src/test/pages/Settings.test.tsx`

- [ ] Remove Tabs and render Permissions, Application, Dictation Shortcuts, Dictation, Paste, Local AI, Advanced, and Software Update as one page.
- [ ] Remove Enable LLM correction from Settings because AI Provider owns that global toggle.
- [ ] Remove Auto-copy and macOS Paste delay because they do not independently affect the current Mac pipeline.
- [ ] Hide CUDA GPU acceleration on macOS while keeping CPU threads and log level.
- [ ] Show the active Local Polish engine and whether Apple Foundation Models is eligible.
- [ ] Test that no tablist exists, removed controls are absent, every remaining control patches the correct section, and Apple eligibility is visible.

## Task 6: Apple Foundation Models verification and documentation

**Files:**
- Modify: `docs/reports/apple-foundation-models-vs-qwen.md`
- Modify: `README.md`
- Test: `backend/tests/unit/test_apple_polish.py`

- [ ] Record the official FoundationModels framework name, macOS 26 requirement, and App Intents distinction from Apple Docs MCP.
- [ ] Test warmup, JSON protocol, timeout cleanup, unavailable states, and fallback to Qwen.
- [ ] Keep Apple optional on eligible Macs because measured latency remains slower than Qwen for short rewrites.
- [ ] Add a real installed-app check that selects Apple, reaches Ready, and restores Auto.

## Task 7: Mac-only verification, CI repair, commit, PR, merge, and cleanup

**Files:**
- Modify: any files reported by the CI Ruff version
- Modify: `graphify-out/` via `graphify update . --force`

- [ ] Upgrade local Ruff or reproduce the CI version and fix all repository lint findings.
- [ ] Run backend, desktop, Rust, Apple helper, actual installed app TextEdit paste, and Graphify checks.
- [ ] Commit each task separately and push to the existing feature branch.
- [ ] Wait for required macOS and landing checks, merge the PR, and delete the feature branch.
- [ ] Remove local rollback copies and old build intermediates while keeping the installed app and user data.
