# Ground Control Reliability, Latency, Voice and Design Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. Work on `main` only after the user-authorized merge. Keep Mac scope unless a shared backend type requires a platform-neutral guard.

**Goal:** Make Ground Control 1.5.0 reliable in every full-screen Space, preserve meaning in polish, keep cloud polish within a predictable wait budget, speak complete sentences, show honest progress, improve About and navigation, and deploy the reviewed landing page.

**Architecture:** Keep the Python backend, Rust/Tauri shell, React renderer, and isolated Phonon/Kokoro workers. Fix native window mutations at the Rust boundary, move cloud polish behind a compact prompt and hard deadline, stop rejected cloud output from triggering a second LLM call, and stream explicit pipeline stages to the renderer. Preserve the existing local-first and model-on-demand design.

**Tech Stack:** Rust/Tauri/AppKit, Python 3.12/FastAPI, React 19/TypeScript, Zustand, TanStack Query, pytest, Vitest, GitHub Actions Pages/release workflows.

**Spec:** User reliability, latency, voice, design, landing-page, and deployment request dated 2026-12-31, plus the redacted log and crash diagnosis recorded below.

## Evidence and Root Causes

- `groundcontrol-2026-12-31-033137.ips` is an `EXC_BREAKPOINT` in AppKit `setCollectionBehavior:` while running `Must only be used from the main thread`. `reopen_overlay` is async and calls `configure_floating_window` directly. The earlier `NSFloatingWindowLevel` is below the status level used by full-screen utilities.
- The 2026-12-31 log contains 55 completed pipelines. Cloud/local correction combined was median about 2.4 seconds, p95 about 11.2 seconds, maximum 13.6 seconds. Fifteen default runs fell through `Local correction applied` to `LLM post-processing complete`, a second LLM call. Long recordings included a 115.45 second / 240 word transcript that spent 12.289 seconds in that fallback and logged `corrected_length=0`.
- `CorrectionRuntime.correct` returns `None` when cloud output fails validation. `DefaultTranscriptionPipeline` then treats that as permission to call the general LLM again with the legacy prompt. An empty model string can replace the raw transcript because final selection checks `is not None` instead of non-empty content.
- `SentenceChunker` starts at 36 characters and cuts at commas, semicolons, hyphens, or spaces. That deliberately creates sub-sentence TTS segments and causes audible mid-sentence resets.
- `LLMProvider.generate` has no per-call timeout. Provider read timeout is 120 seconds.
- The default fidelity validator does not protect negation or ordered content, so a lexical-looking rewrite can change meaning.
- All three landing-page tests pass locally, but the local work is uncommitted and still advertises 1.4.0.

## Global Constraints

- Do not bundle model weights. Do not add fastembed or another TTS/audio backend.
- Keep the public stack: no Python-to-Rust rewrite in this release.
- Use no em dashes in user-facing strings or docs added by this work.
- Preserve a macOS-first product surface. Windows behavior may share pure code but is not part of installed-app validation.
- Default mode edits only clear dictation mistakes. It must not rewrite style, tone, order, negation, names, numbers, questions, or commands.
- Cloud polish deadline is 4.0 seconds. A timed-out or rejected polish keeps the raw transcript.
- Cloud prompts contain no long few-shot examples. Local prompts keep compact examples where the small model benefits.
- Voice Agent speaks complete sentences up to the hard per-chunk cap. It never cuts at commas, semicolons, hyphens, or spaces inside a sentence under the cap.
- Native AppKit window properties change only on the main thread.
- The existing uncommitted `landing-page/` work belongs to the user. Review it, fix release metadata/build output only, and include it in this release branch.

## Review Focus

1. Reopening the overlay from Settings while an app is full screen must not crash or leave the overlay missing until relaunch.
2. A slow, rejected, timed-out, or empty cloud response must never paste an empty transcript or trigger a second cloud request.
3. Default polish must reject changed negation, reordered facts, unrelated replacements, and dropped content, while accepting spelling, inflection, contraction, filler, and explicit self-correction edits.
4. Streaming Voice Agent answers must produce one TTS chunk per complete sentence, including decimals, abbreviations, quotes, and question marks, until the hard cap forces a long-sentence fallback.
5. Pipeline progress and final delivery must clear correctly after timeout, skip, error, reconnect, or a second recording.
6. Landing deep links, version metadata, docs, demo, and static build output must all describe 1.5.0 and deploy from `main`.

---

### Task 1: Main-thread full-screen overlay and native stability

**Files:**
- Modify: `apps/desktop/src-tauri/src/lib.rs`
- Test: Rust unit tests in `apps/desktop/src-tauri/src/lib.rs`; installed-app overlay reopen and full-screen check

**Interfaces:**
- `floating_collection_behavior() -> NSWindowCollectionBehavior`
- `floating_window_level() -> NSWindowLevel` returning `NSStatusWindowLevel`
- `apply_floating_window(&NSWindow, MainThreadMarker)` contains every AppKit setter and can only compile on the main thread
- `configure_floating_window(&WebviewWindow) -> tauri::Result<()>` applies immediately on the main thread or uses `run_on_main_thread`
- `refresh_floating_windows(&AppHandle)` re-applies behavior to `overlay` and `overlay-menu`

- [ ] Add a pure Rust test for collection behavior, level, and source-independent level value. Run `cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml --lib floating_window` and observe the current level assertion fail.
- [ ] Move AppKit calls into `apply_floating_window`; set collection behavior, status level, `setHidesOnDeactivate(false)`, and `setCanHide(false)`.
- [ ] Make `configure_floating_window` dispatch whenever `MainThreadMarker::new()` is `None`. Use the same safe path from `reopen_overlay`, setup, and overlay menu creation.
- [ ] Call `refresh_floating_windows` from both backend monitor loops after each health-poll sleep, before health checks. It must be cheap and main-thread dispatched.
- [ ] Run the Rust unit suite. Expected: all tests pass and no dead-code warnings.
- [ ] Commit the native fix.

### Task 2: Cloud polish deadline, compact prompt, warm connection, and raw fallback

**Files:**
- Modify: `backend/groundcontrol/config/settings.py`
- Modify: `backend/groundcontrol/corrections/_prompts.py`
- Modify: `backend/groundcontrol/corrections/_service.py`
- Modify: `backend/groundcontrol/llm/_types.py`
- Modify: `backend/groundcontrol/llm/_http_providers.py`
- Modify: `backend/groundcontrol/llm/_llama_cpp.py`
- Modify: `backend/groundcontrol/pipeline/_runner.py`
- Modify: `backend/tests/unit/test_local_corrections.py`, `backend/tests/unit/test_pipeline.py`, provider tests

**Interfaces:**
- `CorrectionSettings.cloud_timeout_seconds: float = 4.0` with `ge=1.0, le=30.0`
- `build_cloud_messages(text: str, *, mode_id: str = "default", mode_prompt: str | None = None) -> list[dict[str, str]]`
- `_cloud_output_budget(text: str, configured_max: int) -> int` with `min(configured_max, max(48, ceil(words * 1.5) + 24))`
- `LLMProvider.generate(..., timeout: float | None = None) -> str`; HTTP providers pass the override to `httpx` for that call only
- `CorrectionRuntime.uses_general_llm: bool` true when provider is `cloud`
- `DefaultTranscriptionPipeline._stage(stage_callback, stage)` and `_nonempty_text(value) -> str | None`

- [ ] Write failing tests: cloud built-in default prompt is substantially shorter than local and contains no few-shot examples; a 240 word source requests at most 384 output tokens and passes `timeout=4.0`; provider timeout or validation failure returns `None`; `uses_general_llm=True` prevents legacy LLM fallback; empty fallback text preserves raw; cloud warm-up calls provider warm-up.
- [ ] Add concise cloud system and per-mode task text in `_prompts.py`. Built-in cloud modes ignore verbose local templates. Custom prompts remain available but are sent alone without the local few-shot system prompt.
- [ ] Implement `timeout` on the protocol and every provider. LlamaCpp accepts and ignores the network timeout parameter.
- [ ] Run cloud correction through `build_cloud_messages`, `_cloud_output_budget`, and `provider.generate(..., timeout=cfg.cloud_timeout_seconds)`. Catch timeout/LLM errors and log a structured warning without exposing transcript text.
- [ ] Change the pipeline fallback condition to `not correction_uses_general_llm`; strip model output before accepting it and use `corrected_text if corrected_text else raw_text`.
- [ ] Warm cloud HTTP connections from `CorrectionRuntime.warm_up`; let `warm_loaded` warm cloud providers too because there is no local weight state.
- [ ] Run focused correction, provider, and pipeline tests. Expected: all pass, including the empty-output and long-input cases.
- [ ] Commit backend latency and fallback changes.
- [ ] After the build is installed, send synthetic 20 word and 240 word requests through `/api/corrections/process`. Expected: each completes under 4 seconds or returns 503/raw fallback, never an empty string.

### Task 3: Minimal-edit fidelity for Default and meaning protection for every mode

**Files:**
- Modify: `backend/groundcontrol/corrections/_prompts.py`
- Modify: `backend/groundcontrol/config/settings.py`
- Modify: `backend/tests/unit/test_local_corrections.py`

**Interfaces:**
- `_normalise_negations(text: str) -> str` expands common `n't`, `cannot`, and curly apostrophes for comparison only
- `_ordered_content_tokens(text: str) -> list[str]`
- `_preserves_default_sequence(source: str, output: str) -> bool`
- `_negation_signature(text: str) -> tuple[tuple[str, int], ...]`

- [ ] Add failing sanitizer tests for changed negation (`is not ready` to `is ready`), reordered facts (`dog bit man` to `man bit dog`), changed day, changed recipient, and dropped content. Add passing tests for spelling, inflection, contraction expansion, fillers, punctuation, and existing self-corrections.
- [ ] Update local Default prompt to say: make the smallest edit set, do not improve style, do not reorder or replace words, leave uncertain text unchanged, and return input unchanged when it is already clear.
- [ ] Require no-correction Default output to preserve negation signature and an ordered lexical mapping of every source content token, while allowing removable fillers and false starts. Preserve the correction-cue path but keep the unrelated-new-token guard.
- [ ] Require negation preservation for all modes without a correction cue and raise tone content retention from 0.60 to 0.70.
- [ ] Run the real local Qwen 1.5B model on safe synthetic examples: a question, a command, a negated sentence, a normal typo/inflection, and the reported temporal correction. Expected: unchanged meaning; rejected rewrites keep raw.
- [ ] Run correction tests and commit.

### Task 4: Complete-sentence Voice Agent speech

**Files:**
- Modify: `backend/groundcontrol/voice/_chunker.py`
- Modify: `backend/tests/unit/test_sentence_chunker.py`
- Test: `backend/tests/unit/test_voice_agent_service.py`

**Interfaces:**
- `FIRST_MIN_CHARS = 16`, `MAX_CHARS = 420`
- `SentenceChunker(*, first_min_chars: int = FIRST_MIN_CHARS, max_chars: int = MAX_CHARS)`
- `_next_cut` emits the earliest safe complete sentence boundary at or above minimum size; only text beyond `max_chars` without a boundary uses clause, word, or hard fallback.

- [ ] Add failing tests that a comma-containing sentence is emitted as one chunk, each sentence in a streamed paragraph is intact, terminal punctuation plus closing quote stays together, short later sentences remain their own chunks, and no chunk exceeds 420 characters.
- [ ] Replace growth-target clause chunking with sentence-first logic. Keep abbreviation/decimal/initial handling, markdown safety, newline list boundaries, code-fence suppression, and delta-size invariance.
- [ ] Update obsolete growth/clause tests to express the new contract. Add one Voice Agent service test asserting spoken chunks equal complete normalised sentences.
- [ ] Run `pytest backend/tests/unit/test_sentence_chunker.py backend/tests/unit/test_voice_agent_service.py -q`. Expected: all pass.
- [ ] Commit the speech cadence change.

### Task 5: Honest pipeline stages and low-wait progress UI

**Files:**
- Modify: `backend/groundcontrol/pipeline/_types.py`, `_runner.py`, `_session.py`
- Modify: `backend/groundcontrol/api/models.py`
- Modify: `apps/desktop/src/types/api.ts`
- Modify: `apps/desktop/src/stores/recording.ts`
- Modify: `apps/desktop/src/hooks/useDesktopEvents.ts`
- Modify: `apps/desktop/src/pages/Dashboard.tsx`
- Modify: `apps/desktop/src/components/overlay/OverlayIndicator.tsx`
- Test: backend pipeline/session tests; `Dashboard.test.tsx`, recording store tests, `OverlayIndicator.test.tsx`

**Interfaces:**
- WebSocket type `pipeline_stage`, payload `{ "stage": "transcribing" | "polishing" | "delivering" }`
- `TranscriptionPipeline.run(..., stage_callback: Callable[[str], None] | None = None)`
- Frontend `ProcessingStage = "transcribing" | "polishing" | "delivering" | null`
- Recording store field `processingStage: ProcessingStage`; set `transcribing` on stop/start, update on stage, clear to `null` on result/skip/error/cancel/disconnect

- [ ] Add failing pipeline/session tests expecting `transcribing` before STT, `polishing` only when correction/LLM runs, and `delivering` before clipboard/paste.
- [ ] Add failing frontend tests for heading/subtext changes, timeout-safe clearing, and overlay timeout reset on each stage.
- [ ] Publish stages through `PipelineSession`; ignore callback publication failures so UI progress can never break transcription.
- [ ] Add `pipeline_stage` to backend/frontend WebSocket types and reducer handling. Show `Transcribing…`, `Polishing your text…`, or `Finishing up…` with concise reassuring subtext. Never claim cloud progress when only local processing is running.
- [ ] Run focused backend and desktop tests. Expected: all pass.
- [ ] Commit progress UX.

### Task 6: Idle keep-warm for first-use latency

**Files:**
- Modify: `backend/groundcontrol/runtime_warmup.py`
- Modify: `backend/groundcontrol/api/app.py`
- Modify: `backend/tests/unit/test_runtime_warmup.py`

**Interfaces:**
- `IdleWarmupScheduler(coordinator, *, interval_s: float = 600.0, should_skip: Callable[[], bool] | None = None)` with `start()`, `stop()`, `tick()`
- `tick()` calls `coordinator.request(force=True)` unless skipped

- [ ] Add failing scheduler tests for periodic forced request, recording skip, and clean stop.
- [ ] Start the scheduler during lifespan startup and stop it in shutdown. Keep `RuntimeWarmupCoordinator` loaded-only behavior so idle keepalive never cold-loads a model.
- [ ] Extend `CorrectionRuntime.warm_loaded` so cloud HTTP connections warm without loading local weights.
- [ ] Run runtime warm-up tests. Expected: all pass with no lingering threads.
- [ ] Commit.

### Task 7: Dedicated About navigation and richer About/Footer design

**Files:**
- Modify: `apps/desktop/src/components/layout/Sidebar.tsx`
- Modify: `apps/desktop/src/pages/About.tsx`
- Modify: `apps/desktop/src/test/components/layout.test.tsx`
- Modify: `apps/desktop/src/test/pages/About.test.tsx`

**Interfaces:**
- `BOTTOM_NAV_ITEMS` includes visible `about` entry using the `Info` icon
- Version becomes non-interactive status text and no longer navigates
- About footer is a semantic `<footer>` with product identity, macOS/local/private/open-source chips, and links to website, GitHub, licenses, and releases

- [ ] Add failing Sidebar tests: visible About button, active state on About, version text is not a navigation button.
- [ ] Add failing About tests for footer identity and links while preserving version, diagnostics, principles, and license assertions.
- [ ] Add the dedicated About item before Settings or in the visible bottom group. Keep the compact bottom hierarchy. Remove version click handler and About prefetch from version.
- [ ] Refine About surfaces with restrained Apple-style material hierarchy: stronger hero identity, clearer section rhythm, softer depth, crisp labels, and a footer that feels authored rather than a repeated logo strip. Use system SF typography and existing semantic tokens.
- [ ] Run focused layout/About tests and capture installed light/dark visual checks.
- [ ] Commit desktop design changes.

### Task 8: Review, update, build, and deploy the local landing page

**Files:**
- Include user-owned changes under `landing-page/`
- Modify: `landing-page/src/lib/constants.ts`, `landing-page/index.html`, `landing-page/public/llms.txt`, `landing-page/src/components/pages/ChangelogPage.tsx`, generated `landing-page/dist/**`

**Interfaces:**
- `APP_VERSION = "1.5.0"` and JSON-LD `softwareVersion = "1.5.0"`
- Changelog top release 1.5.0 describes reliability, sentence speech, cloud deadline, fidelity, About, and landing refresh
- Download CTA continues to `https://github.com/GautamVhavle/Ground-Control/releases`

- [ ] Review every user change for broken links, invalid JSX, version drift, duplicate IDs, accessibility names, mobile overflow, and stale 1.4.0 metadata.
- [ ] Run `npm run lint`, `npm test -- --run`, and `npm run build` in `landing-page/`. Expected: all pass and `postbuild` writes docs, changelog, roadmap, community, privacy, demo, pitchdeck, 404, and sitemap.
- [ ] Run the built site locally and visually inspect desktop and mobile views of landing, demo, docs, and changelog. Verify download links and current version text.
- [ ] Update only necessary release metadata and generated `dist`; preserve the user's visual direction.
- [ ] Commit landing-page changes separately from app changes.

### Task 9: Version 1.5.0, documentation, verification, and release

**Files:**
- Modify: `CHANGELOG.md`, `package.json`, `apps/desktop/package.json`, `apps/desktop/src-tauri/Cargo.toml`, `apps/desktop/src-tauri/Cargo.lock`, `apps/desktop/src-tauri/tauri.conf.json`, `backend/pyproject.toml`, `backend/uv.lock`, `backend/groundcontrol/__init__.py`
- Refresh: `graphify-out/**` from a clean worktree containing the committed branch

- [ ] Add the complete 1.5.0 changelog with root causes, latency budget, tests, and measured installed results.
- [ ] Bump every version source and lock entry to 1.5.0.
- [ ] Run official CI-equivalent checks in parallel: backend Ruff/format/Pyright/unit tests; desktop ESLint/TypeScript/Vitest; Rust fmt/tests; landing lint/tests/build.
- [ ] Build frozen sidecar, workers/helper as needed, signed/ad-hoc app bundle, and DMG. Install to `/Applications/Ground Control.app` only after local checks pass.
- [ ] Installed Mac validation: launch health/version, Option dictation, Option+Space agent, Turn off, TextEdit synthetic paste with trailing space and clipboard restore, slow-cloud raw fallback under deadline, local polish meaning checks, Voice Agent whole-sentence synthesis in null-audio mode, overlay reopen, and overlay across full-screen Spaces. Stop any agent audio before it can play through the user's headphones.
- [ ] Refresh Graphify on a clean worktree at the final branch commit, commit graph output, and run a final diff review.
- [ ] Push feature branch, open PR, wait for both CI tracks, merge with a merge commit only, delete local and remote branch, pull main, tag `v1.5.0`, and wait for the Release macOS and Deploy landing page workflows. Verify release assets, updater manifest, and live Pages content.
