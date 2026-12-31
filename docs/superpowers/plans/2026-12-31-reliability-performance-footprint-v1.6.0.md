# Ground Control 1.6 Reliability, Performance and Footprint Plan

> **For agentic workers:** Execute this plan task by task with TDD. Track each completed task in the ledger. Steps use checkbox syntax.

**Goal:** Remove the remaining dictation failure modes, make Cloud Polish reliable for short and very long transcripts, reduce idle and Voice Agent latency, restore the browser E2E gate, close dependency audit gaps and reduce local build footprint.

**Architecture:** Keep the current Tauri, Python backend, isolated Phonon and voice workers. Add bounded audio callback recovery inside the existing capture engine, send strict system-role editing instructions to cloud models, scale cloud deadlines and token budgets with transcript length, disable hidden reasoning for spoken chat streaming, and strengthen CI and local cleanup without adding runtime dependencies.

**Tech Stack:** Rust/Tauri, Python 3.12, FastAPI, sounddevice/PortAudio, MLX/Phonon, OpenCode Go OpenAI-compatible HTTP, React 19, Playwright, Vitest, GitHub Actions.

**Spec:** This plan implements the confirmed 1.5.0 audit findings dated 2026-12-31.

## Global Constraints

- Preserve the existing Tauri, Python and isolated worker architecture.
- Do not bundle speech, polish or voice model weights.
- Keep raw transcript as the failure fallback whenever Cloud Polish times out, returns empty text or fails fidelity validation.
- Default polish must preserve meaning, wording, order, names, numbers and negation.
- Do not add hardcoded grammar rewrites.
- Keep short cloud requests bounded by the existing 4 second base deadline.
- Scale long-request deadlines and output token budgets with transcript length, capped safely.
- Do not play test audio through speakers or headphones. Use synthetic WAV and null-audio paths.
- Never print API keys, transcript text or other user data in logs and test reports.
- No em dashes in user-facing text.
- Keep macOS as the installed validation target.

## Review Focus

- A hold-to-talk recording whose PortAudio callbacks stop for more than 750 ms must recover and retain both the pre-stall and post-recovery audio.
- A callback from an old stream generation must never append duplicate audio after recovery.
- A capture session stopped while recovery is in progress must still drain every captured sample.
- A 44 word over-edited cloud response must be rejected with a specific reason, while a strict system-role edit of the same input must be accepted.
- A 1000 word cloud dictation must receive a timeout above the 4 second short-text base and an output budget large enough for the response.
- The first request after 28 minutes idle must benefit from a keepalive shorter than the observed page-out window, while unloaded models remain unloaded.
- Voice Agent streaming must disable hidden reasoning without changing Ask AI's default behavior.
- The Playwright settings suite must exercise the current unified settings page, and CI must run it.
- Root development dependencies must pass a full pnpm audit, and local cleanup must never delete the installed app or user model cache.

---

### Task 1: Audio capture stall detection and recovery

**Files:**

- Modify: `backend/groundcontrol/audio/_capture.py`
- Modify: `backend/groundcontrol/recording/_controller.py`
- Test: `backend/tests/unit/test_audio_capture.py`

**Interfaces:**

- Produces: `SounddeviceCaptureEngine.recovery_count: int` property returning completed stream recoveries for the current recording.
- Produces: `SounddeviceCaptureEngine._check_callback_liveness(now: float | None = None) -> bool`, returning `True` when recovery was started.
- Produces: generation-aware `_audio_callback(..., generation: int | None = None)` that ignores stale callbacks.
- Consumes: existing clock injection for deterministic tests.

- [ ] Write failing tests using a fake `sounddevice.InputStream` whose first stream stops invoking callbacks after one chunk. Advance the fake clock beyond 750 ms, run the liveness check, and assert the first stream is aborted, a second stream opens, new chunks append, stale first-stream callbacks are ignored, and `recovery_count == 1`.
- [ ] Add a failing test that calls `stop()` during recovery and asserts the captured buffer from before recovery is drained and no replacement stream remains active.
- [ ] Run the focused tests and verify they fail.
- [ ] Add a daemon watchdog started with recording and stopped with recording. Track `_last_callback_at`, `_generation`, `_recovering` and `_recovery_count` under the existing locks. After 750 ms without callbacks, detach the stalled stream, mark its generation stale, asynchronously abort and close it, and open a replacement with the same device, rate and gain using up to three delayed attempts. Treat `_active` as the recording-session flag so buffer draining still works if recovery has not completed. Update the controller stop log to include recovery count when present.
- [ ] Run `pytest backend/tests/unit/test_audio_capture.py backend/tests/unit/test_recording_controller.py -q` and verify all pass.
- [ ] Commit: `fix(audio): recover stalled PortAudio callbacks during recording`.

### Task 2: Strict Cloud Polish prompts, long-input budgets and rejection diagnostics

**Files:**

- Modify: `backend/groundcontrol/corrections/_prompts.py`
- Modify: `backend/groundcontrol/corrections/_service.py`
- Modify: `backend/groundcontrol/config/settings.py`
- Modify: `backend/groundcontrol/llm/_http_providers.py`
- Modify: `backend/groundcontrol/llm/_types.py`
- Test: `backend/tests/unit/test_local_corrections.py`, `backend/tests/unit/test_new_providers.py`

**Interfaces:**

- Produces: `OpenAICompatibleProvider.generate_messages(messages, *, temperature=0.3, max_tokens=1024, timeout=None, reasoning_effort=None) -> str`. `OpenCodeGoProvider` inherits it. Azure uses the same payload shape.
- Produces: `cloud_timeout_budget(text: str, base_seconds: float, max_seconds: float) -> float`. Short text up to 48 words returns `base_seconds`. Each word above 48 adds 0.04 seconds, capped at `max_seconds`.
- Produces: `sanitize_output_with_reason(raw, source_text, mode_id) -> tuple[str | None, str | None]` while `sanitize_output` remains a compatibility wrapper.
- Produces: `CorrectionSettings.cloud_max_tokens` default 8192, bounds 512 to 32768, and `CorrectionSettings.cloud_timeout_max_seconds` default 60, bounds 4 to 120.

- [ ] Add failing tests for structured cloud messages using a strict system role, mode task wording, and no local few-shot examples.
- [ ] Add a failing test proving the stored-pattern over-edit rejection returns reason `meaning_rewrite` while the strict structured response is accepted.
- [ ] Add failing tests for timeout scaling, long-output budgets, provider message payloads and empty-content handling.
- [ ] Implement `generate_messages` on OpenAI-compatible and Azure providers, reuse the existing response parser and reasoning-effort fallback, and keep `generate(prompt)` as the single-string path.
- [ ] Change cloud messages so the system role says the model is a verbatim copy editor, allows only clear dictation errors, filler and explicit self-corrections, forbids paraphrase and omission, and requires unchanged words to be copied exactly. The user message carries only the selected mode task and input/output markers.
- [ ] In `_correct_cloud`, call `generate_messages` when available and flatten only for providers without it. Compute deadline with `cloud_timeout_budget(text, cfg.cloud_timeout_seconds, cfg.cloud_timeout_max_seconds)` and output cap with `cloud_output_budget(text, cfg.cloud_max_tokens)`. Log elapsed time, timeout, word counts and rejection reason without transcript text.
- [ ] Add structured rejection reasons for empty, refusal, runaway, too_short, placeholder, correction_unresolved, negation_changed, meaning_rewrite, number_changed, proper_name_missing and tone_drift.
- [ ] Replay the stored failing input privately through the provider and assert only pass/fail, changed token counts and latency. Never write its text to logs or tests.
- [ ] Run focused correction, provider and settings tests plus ruff, format and pyright.
- [ ] Commit: `fix(cloud): send strict editing prompts and scale long dictations`.

### Task 3: Idle keepalive and Voice Agent first-audio latency

**Files:**

- Modify: `backend/groundcontrol/runtime_warmup.py`
- Modify: `backend/groundcontrol/llm/_types.py`
- Modify: `backend/groundcontrol/llm/_http_providers.py`
- Modify: `backend/groundcontrol/llm/_llama_cpp.py`
- Modify: `backend/groundcontrol/voice_agent/_service.py`
- Test: `backend/tests/unit/test_runtime_warmup.py`, `backend/tests/unit/test_new_providers.py`, voice agent tests

**Interfaces:**

- Produces: `stream_chat(..., reasoning_effort: str | None = None)` on the chat provider protocol and all implementations.
- Changes: `IdleWarmupScheduler` default interval from 600 seconds to 180 seconds and remains loaded-only.

- [ ] Add failing tests asserting the default idle interval is 180 seconds, unloaded models are never cold-loaded, and recording still skips keepalive.
- [ ] Add a failing provider payload test asserting `reasoning_effort="none"` is present only when requested for streaming chat.
- [ ] Add a failing Voice Agent service test asserting spoken replies request `reasoning_effort="none"` while Ask AI keeps the existing default.
- [ ] Thread the optional reasoning hint through OpenAI-compatible, Azure, Ollama, Anthropic and custom stream methods. Providers without the control ignore it.
- [ ] Pass `reasoning_effort="none"` in Voice Agent streaming calls only.
- [ ] Keep the voice engine loaded-only warmup during barge-in and do not add startup preloading that would increase idle memory.
- [ ] Run focused warmup, provider, pipeline and Voice Agent tests plus pyright.
- [ ] Commit: `perf(voice): shorten idle keepalive and cut voice reasoning latency`.

### Task 4: Unified progress copy, dashboard resilience and browser E2E gate

**Files:**

- Modify: `apps/desktop/src/pages/Dashboard.tsx`, `apps/desktop/src/components/overlay/OverlayIndicator.tsx`
- Modify: `apps/desktop/e2e/helpers.ts`, `apps/desktop/e2e/settings.spec.ts` and any stale E2E specs
- Modify: `.github/workflows/ci.yml`
- Test: desktop Vitest tests and Playwright E2E suite

**Interfaces:**

- Consumes: existing `pipeline_stage` WebSocket payload.
- Produces: CI job `Frontend browser E2E` running Playwright Chromium against mocked backend.

- [ ] Change cloud polishing copy in Dashboard and overlay to say long dictation can take a few extra seconds and the raw transcript stays safe. Update Vitest expectations.
- [ ] Make settings access in Dashboard defensive with `settings?.corrections?.enabled` so partial or older backend payloads render instead of crashing.
- [ ] Update the shared Playwright mock settings to include corrections, modes, hotkeys, speech and update fields required by the current UI.
- [ ] Replace obsolete five-tab settings assertions with current unified settings section assertions for startup, hotkeys, overlay reopen, dictation, VAD, microphone and provider controls.
- [ ] Run the complete Playwright suite, fix remaining stale selectors or mock payloads, and require every spec to pass.
- [ ] Add a parallel Ubuntu CI job that installs pnpm dependencies and Chromium, then runs `pnpm --filter @ground-control/desktop test:e2e -- --project=chromium`. Upload Playwright artifacts only on failure.
- [ ] Run desktop lint, typecheck, Vitest and Playwright locally.
- [ ] Commit: `test(desktop): restore browser E2E coverage and harden progress UI`.

### Task 5: Dependency security and local footprint cleanup

**Files:**

- Modify: `package.json`, `pnpm-lock.yaml`, `.github/dependabot.yml`, `.github/workflows/ci.yml`, `.github/workflows/release.yml`
- Create: `scripts/security/osv-audit.py`, `scripts/macos/clean-local-build.sh`
- Modify: `docs/DEVELOPMENT.md`, `docs/TESTING.md`

**Interfaces:**

- Produces: `scripts/security/osv-audit.py --ecosystem crates.io --lockfile apps/desktop/src-tauri/Cargo.lock --allow RUSTSEC-2026-0370,RUSTSEC-2026-0371,RUSTSEC-2026-0372` returning non-zero on new advisories.
- Produces: `scripts/macos/clean-local-build.sh [--dry-run]` removing only gitignored build output, Playwright artifacts and temp logs, never `/Applications/Ground Control.app` or user model caches.

- [ ] Add failing audit command proving the current root lockfile fails full `pnpm audit --audit-level=high`.
- [ ] Remove the unused root `vite` devDependency or update it to 8.4.6, regenerate `pnpm-lock.yaml`, and confirm full pnpm audit, landing npm audit and landing build pass.
- [ ] Add the root npm directory and weekly schedules to Dependabot while keeping existing groups and ignores.
- [ ] Add Python `pip-audit` to the existing backend CI track with only `CVE-2026-137940` explicitly ignored and a dated comment explaining the unused ImageMath path.
- [ ] Add the standard-library OSV script for Cargo.lock and run it with the three cross-platform unmaintained Rust advisories explicitly allowed.
- [ ] Add a release artifact gate that fails if the DMG exceeds 450 MB, preserving a measurable ceiling.
- [ ] Implement the safe cleanup script with dry-run output and tests or shell smoke coverage. Run it after the local build verification.
- [ ] Run full pnpm audit, landing audit, OSV audit and cleanup dry-run.
- [ ] Commit: `chore(security): audit dependencies and prune local build output`.

### Task 6: Version 1.6.0, documentation, full verification and release

**Files:**

- Modify: `CHANGELOG.md`, `package.json`, `backend/pyproject.toml`, `backend/uv.lock`, `backend/groundcontrol/__init__.py`, `apps/desktop/package.json`, `apps/desktop/src-tauri/Cargo.toml`, `apps/desktop/src-tauri/Cargo.lock`, `apps/desktop/src-tauri/tauri.conf.json`
- Modify: landing version metadata, changelog and generated `landing-page/dist/**`
- Modify: `README.md` only if 1.6 user-facing capabilities need updating

- [ ] Bump every app and package version to 1.6.0 and add a concise 1.6.0 changelog covering capture recovery, long-dictation scaling, stricter cloud edits, faster idle and voice response, E2E coverage, audits and cleanup.
- [ ] Update landing `APP_VERSION`, JSON-LD, `llms.txt`, hero release note and changelog entry to 1.6.0. Keep the existing visual design.
- [ ] Run the full backend suite, ruff, format and strict pyright; full desktop lint, typecheck, Vitest and Playwright; landing lint, tests, build and postbuild; Rust tests.
- [ ] Build frozen sidecar and app, install to `/Applications/Ground Control.app`, and verify version 1.6.0 health.
- [ ] Installed validation: synthetic short and long dictations through Phonon, Cloud Polish and TextEdit paste, including a long transcript above 4 seconds of cloud work; Voice Agent null-audio complete sentence benchmark; overlay reopen and full-screen appearance; no new crash reports; no speaker playback.
- [ ] Refresh Graphify from committed source, commit separately, push feature branch, open PR, wait for CI including E2E and security, merge with a merge commit, delete branch, tag `v1.6.0`, and verify release and GitHub Pages deployment.
