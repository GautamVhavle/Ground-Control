# Changelog

All notable changes to Ground Control are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [1.8.1] - 2027-01-02

### Fixed

- **Truthful AI provider connections.** Saving OpenCode Go credentials without an API key could still show a success notification, while the public model catalog loaded without authentication. The provider then looked usable even though every request returned `401 Unauthorized`. OpenCode Go now requires a trimmed API key and a selected live-catalog model, validates the key through the authenticated usage endpoint, and checks that the selected model exists before marking the connection ready.
- **Save and connect verification.** Saving credentials now runs the real provider connection check. The app reports `Provider connected` only after that check succeeds, or shows the exact authentication error when it fails. The enable switch stays locked until the provider is connected, and models cannot be fetched for OpenCode Go without a key.
- **Authentication failures are real failures.** Generic OpenAI-compatible and Azure providers no longer treat `401` or `403` responses as a successful connection. Generation errors also name authentication failure clearly instead of only showing a raw `401 Unauthorized`.
- **No unauthenticated OpenCode Go requests.** Every OpenCode Go request now requires both the API key and selected model, trims surrounding whitespace, sends the current Ground Control version in its User-Agent, and never sends a request when either value is missing.

### Changed

- **Provider-grouped onboarding model list.** The speech model step keeps Phonon 2.5 English as the default and the only model downloaded automatically. Fermion Research, Telegram TinyASR and OpenAI Whisper now appear as organized provider groups with their logos, languages, sizes and download status. TinyASR previews six featured packs with a control to reveal all 37.
- **Cleaner onboarding hierarchy.** The default model gets a single focused card, other models use compact two-column rows, and the list uses the full onboarding width without nested scrollbars or horizontal overflow.

### Verified

- The live OpenCode Go usage endpoint rejected an invalid test key, and the public model fetch route returned `401` with the actionable key message instead of returning an unauthenticated catalog.
- Backend unit and integration suite: 2,407 passed, 4 skipped. Desktop suite: 831 passed. Playwright browser suite: 63 passed. Landing suite: 60 passed. Rust suite: 55 passed.
- The redesigned onboarding model step was visually checked at 1200 by 900 with Fermion Research, Telegram TinyASR and OpenAI Whisper visible, provider logos rendered and zero horizontal overflow.

---

## [1.8.0] - 2027-01-01

### Added

- **Telegram TinyASR speech engine.** An isolated native worker runs the pinned Apache-2.0 Rust SIMD runtime on CPU only, reports `int4-simd` metadata, forwards explicit or automatic language selection, and keeps native loading failures away from the sidecar. Phonon 2.5 English remains the only onboarding default.
- **All 37 official TinyASR packs.** Every active pack from the pinned Hugging Face manifest is available on demand with its exact recognition languages, four SHA-256-pinned files and a compact 31 to 48 MB footprint. The catalog covers 94 recognition codes and 74 language families, with optional `tinylid` detection accepted at a 0.4 confidence threshold.
- **Rebuilt Models dashboard.** Engine cards separate runtime readiness and installed counts. Search, task tabs, provider, language family, hardware, status and size sorting make the 51 speech choices, local polish models, local AI and voice easy to scan. Telegram packs show six featured entries first with a disclosure for the rest.
- **Model-aware language controls and imports.** Active multilingual models expose a compact language picker with Auto-detect where supported. The import dialog explains the selected engine format, runtime availability and hardware, and a TinyASR import links one pack folder in place while rejecting multi-pack directories with a clear instruction.
- **Official Telegram mark and notices.** TinyASR cards use the Telegram logo from telegram.org, with source and trademark details recorded in the model notices alongside updated third-party licensing for the TinyASR runtime.

### Fixed

- **TinyASR installed-state checks.** The pinned `tinylid.bin.gz` size was corrected to 3,877,996 bytes, so a completed four-file download is recognized as installed and shown accurately in the UI. Downloads now also fail and remove a partial file when the received byte count differs from the pinned size.
- **Polish routing safety.** Speech routing now preserves a `None` polish result instead of converting it to the string `None` when the active engine, such as TinyASR, does not host an MLX polish model.
- **Strict runtime checks.** Worker bindings, speech subclass metadata and typed word timing now pass strict Pyright checks alongside Ruff.
- **Benchmark fixtures.** API benchmark fixtures now follow the current pytest-asyncio loop scope, and local cleanup accepts both documented argument forms.

### Changed

- **Installer remains model-free.** The frozen TinyASR worker is about 33 MB and contains the runtime and license only. Every TinyASR speech pack, Silero VAD file, tinylid model and tinypar helper downloads on demand with SHA-256 verification.
- **Documentation and landing release.** README, macOS and development guides, API and architecture notes, landing metadata, structured data, llms.txt and the public changelog now describe the TinyASR engine, all 37 packs and version 1.8.0.

### Verified

- Frozen TinyASR worker smoke test loaded the real `en-ru-uk` pack and produced `Please send a quarterly report to the team before Friday afternoon.` in 0.043 seconds with the exact expected transcript.
- The installed 1.8.0 app exposed 54 catalog entries, including 37 TinyASR packs, reported TinyASR as available with CPU-only hardware, downloaded and verified the real pack through the app, loaded it as CPU `int4-simd`, and produced a zero word-error synthetic-voice transcript in 92 ms of speech inference and 150 ms total pipeline time.
- Real by-reference TinyASR import registered the linked folder, preserved all eight original file hashes, and removed only the registration on delete.
- The installed app was rebuilt with no bundled weights. App bundle: 845 MB. DMG: 378 MB, below the 450 MB release budget.
- Backend unit and integration suite: 2,399 passed, 4 skipped. Benchmark suite: 20 passed. Desktop suite: 827 passed. Playwright browser suite: 63 passed. Landing suite: 60 passed. Rust suite: 55 passed.

---

## [1.7.0] - 2026-12-31

### Added

- **Fourteen verified local transcription models.** Models now offers seven Phonon choices (2.5 English, 2.5 Multilingual, Phonon-2, Nano, Phonon-1 Micro, Phonon-1, and Phonon-1 Big) and seven Whisper choices (Tiny, Base, Small, Medium, Distil Large v3, Large v3 Turbo, and Large v3). Every entry is pinned to an official repository revision, file size, and SHA-256 digest, and downloads only when selected.
- **Original provider marks.** Phonon entries show the original Fermion Research mark and Whisper entries show the OpenAI Whisper mark, with a recorded source notice. Runtime-only providers keep the existing icon fallback.
- **Complete custom imports.** Import validation recognizes Phonon 2, 2.5 English, 2.5 Multilingual, Nano, and all three Phonon-1 layouts plus CTranslate2 Whisper directories. Files remain linked in place, explicit ID collisions fail clearly, and automatic collisions receive a safe `-custom` suffix.
- **Custom IDs load and restore reliably.** Speech loading and startup restoration now keep imported registry IDs intact instead of rewriting them into Whisper IDs.

### Fixed

- **Phonon 2.5 custom import profile selection.** Arbitrarily named five-value directories now map to the exact Fermion profile, preserving Phonon 2.5 Multilingual lead padding and final-sigma handling.
- **Fast TDT decoding on current MLX.** The compiled TDT loop normalizes one-element integer outputs before its single host sync, fixing the first-call shape mismatch while keeping the optimized decoder path.
- **Model guidance and honesty.** Large models show RAM, disk, language, and runtime compatibility before download, and raw-file models such as Phonon Nano install directly from their two pinned files.
- **Accurate worker versioning.** The isolated Phonon worker now reports the source package version after editable metadata is refreshed during setup and build.

### Verified

- Real official Phonon 2.5 Multilingual archive loaded from an arbitrary folder name and transcribed the 5-second fixture in about 0.15 seconds warm through the unfrozen worker and 99 ms warm through the frozen 1.7.0 worker, with the correct multilingual profile and 0.25-second leading pad.
- Real official Phonon Nano files loaded and transcribed the same fixture locally.
- Installed macOS 1.7.0 app verified with 14 speech models, original Phonon and Whisper marks, and a full custom import, load, default restore, and removal cycle while preserving the original files.
- Backend suite: 2,334 passed, 1 Windows-only test skipped. Desktop suite: 815 passed. Playwright browser suite: 60 passed. Landing suite: 15 passed. Rust suite: 55 passed.

---

## [1.6.0] - 2026-12-31

### Fixed

- **Audio capture stalls.** A callback-liveness watchdog restarts a stalled PortAudio stream within 750 ms, ignores late chunks from the detached stream generation, and retains every captured sample if recovery fails or recording stops during recovery.
- **Cloud Polish over-editing.** Cloud corrections now use strict system-role copy-editing instructions. The real 44 word dictation that was rejected in 1.5.0 is now accepted without word loss.
- **Long dictation deadlines.** Short cloud requests keep the 4 second base deadline. Longer transcripts gain 0.04 seconds per word above 48 words up to 60 seconds, and output budgets scale up to 8192 tokens.
- **Actionable rejection diagnostics.** Cloud rejection logs include reason, elapsed time, deadline and word counts without logging transcript text.
- **Voice Agent first audio.** Spoken replies request no hidden reasoning from OpenAI-compatible providers, reducing reasoning overhead before the first spoken token.
- **Idle first-use latency.** The loaded-only keepalive now runs every three minutes instead of every ten minutes, without cold-loading unconfigured models.
- **Dashboard resilience.** Partial settings payloads no longer crash the Dashboard, and long-dictation polishing copy no longer promises a short deadline.

### Testing

- Restored the complete Playwright suite against the current unified settings, Models, AI Provider and navigation UI. All 57 browser tests now run in a dedicated CI job.
- Added deterministic tests for stalled callbacks, stale stream generations, stop-during-recovery, dynamic timeout budgets, strict cloud messages, rejection reasons, voice reasoning hints and idle scheduling.

### Security and footprint

- Removed the unused root Vite 6 dependency that carried a critical development-server advisory. Full pnpm and landing production audits are clean.
- Added weekly Dependabot groups for the repository root and every package ecosystem.
- Added Python pip-audit, Cargo OSV auditing and explicit allowlists for the Pillow ImageMath advisory and three non-macOS unmaintained Rust crates.
- Added a 450 MB DMG release gate and `pnpm clean:local`, which safely removes regenerated build output without touching the installed app, model caches or source dependencies.

---

## [1.5.0] - 2026-12-31

### Added

- **Meaning-safe default polishing.** Default now makes the smallest edit set needed for clear dictation mistakes. Cloud models receive a compact task prompt instead of the local model's long examples. Validation protects negation, word order, facts, names, and ordered content while still allowing spelling, inflection, filler, and explicit self-correction edits.
- **Predictable Cloud Polish.** Cloud correction uses a 4 second per-request deadline, output budget sized to the transcript, and a warmed HTTP connection. Timeout or validation failure keeps the raw transcript and never starts a second LLM request.
- **Honest pipeline progress.** Dictation reports transcribing, polishing, and delivering stages through WebSocket events. Dashboard and the floating meter show each stage with reassuring timeout-safe copy.
- **Complete-sentence Voice Agent speech.** TTS now waits for complete sentence boundaries, including commas and clauses inside the sentence, and only falls back to clause or word splitting for text beyond the 420-character safety cap.
- **Dedicated About navigation.** About is a visible bottom-sidebar destination. The version is a static status label, and About ends with a crafted identity footer describing Apple silicon, privacy, and open source.

### Fixed

- **Full-screen overlay reliability.** All AppKit window mutations now run on the main thread. The floating overlay uses status window level, cannot hide on deactivation, and refreshes its collection behavior during the shell monitor loop. This addresses the recorded `setCollectionBehavior` off-main-thread crash and intermittent missing-Space behavior.
- **Long transcript and empty-result failure.** A rejected Cloud Polish response no longer falls through to the legacy LLM prompt. Empty model output can no longer replace raw text. The 115 second transcript case now has a bounded cloud wait and always preserves its STT result.
- **First-use idle paging.** A loaded-only ten-minute keepalive keeps model pages active during long idle periods without cold-loading unconfigured models, while the existing wake hook handles system sleep.
- **Full-screen and short-sentence TTS pauses.** Voice Agent chunks align with complete sentences so Kokoro no longer resets playback at commas or mid-sentence spaces.

### Changed

- **Refreshed landing page.** Includes a guided product tour, live pipeline workbench, voice workspace, privacy model map, resource pages, in-browser Phonon demo, static route shells, updated sitemap and structured data, and 1.5.0 release metadata.
- **About design refinement.** Stronger hero materials, clearer information rhythm, and a richer footer while retaining system diagnostics, principles, and license attribution.

---

## [1.4.0] - 2026-12-31

### Added

- **Voice Agent conversation workspace.** The Voice Agent page now keeps the full exchange in a chat-style workspace with listening, thinking, speaking, loading, error and stopped states. Users can type follow-ups, replay the last answer, copy an answer or start a new chat without a floating Dashboard popover.
- **Both shortcuts at once on macOS.** Hold Option for dictation and Option+Space for Voice Agent. The native hold detector reserves Option+Space for the agent, preempts an Option dictation if needed, and skips redundant mode writes on later holds.
- **Cloud polishing.** AI Providers now offers a Cloud LLM polish engine that uses the configured non-local provider in one model pass. Local Qwen and eligible Apple Foundation Models remain selectable, with provider readiness shown before Cloud can be chosen.

### Improved

- **Faithful model-backed polish.** The polish system prompt now treats every transcript sentence as text to edit, never as a question to answer. Default mode preserves questions, commands and unusual words, rejects invented content and rejects answer-style rewrites. The real 1.5B model resolves the reported day-after-tomorrow correction to the intended final sentence in about 250 ms when warm.
- **Fast actions without cold-load contention.** Hotkey mode switches skip cold polish loading. Dictation returns immediately, starts the model warm-up in the background, and warms only already-loaded models after sleep or long idle periods.
- **Wake-aware warm-up.** The Tauri shell detects a missed health-poll gap after macOS sleep and asks the backend to page loaded speech, polish and Voice Agent models back in before the next hold.
- **Cleaner About and Voice Agent settings.** About now uses a compact glass identity panel, grouped principles, diagnostics, project links and attribution cards. Voice Agent settings use contained sections, consistent controls, a compact native-looking range style and a scrollable dialog that keeps actions visible.
- **Accurate provider readiness and shortcut guidance.** Dashboard, Ask AI, Voice Agent and AI Providers poll a newly enabled provider until it is reachable, then back off. When a separate Voice Agent shortcut exists, Dashboard shows both Option dictation and Option+Space instead of implying that Option asks the agent.

### Fixed

- **Voice Agent can be turned off.** The active card now has an explicit Turn off control. Leaving Voice Agent interrupts any active answer and restores dictation.
- **No false Qwen warming state in Voice Agent.** Local Polish reports standby when unloaded for Ask AI or Voice Agent, so Dashboard and provider surfaces show the active LLM provider instead of a misleading warming state.
- **Kokoro is required before activation.** Backend activation, startup repair, preview errors and the UI now reject Voice Agent when the LLM is disabled or Kokoro-82M is missing. Deleting Kokoro while active also returns the saved mode to Default.
- **Sidebar naming.** The navigation item now reads Voice Agent.
- **Legacy brand and prompt cleanup.** Saved Voice Agent settings that still use the old pre-rename factory prompt migrate to the Ground Control prompt while custom user prompts remain untouched. The selected voice preview button now uses a smaller rounded hover surface clipped inside the row.

### Verification

- Backend unit suite: 2,282 passed, 1 Windows-only test skipped.
- Desktop suite: 809 passed, with ESLint and TypeScript clean.
- Rust suite: 55 passed.
- Real installed Qwen2.5 1.5B check: warm polish completed in 250 ms to 394 ms across the reported correction, temporal repair, question-preservation and filler-removal cases.
- Installed macOS end-to-end check: synthetic speech ran through the frozen Phonon and Polish workers, produced `Can we have a meeting tomorrow?` in 949 ms total (393 ms STT, 335 ms polish), pasted into TextEdit with one trailing space, and restored the clipboard. Native Option and Option+Space events both activated their expected modes, and Turn off restored dictation.

---

## [1.3.3] - 2026-12-30

### Fixed

- **Temporal self-corrections now reach the intended final wording.** Added clear temporal repair examples to the model prompt for changes in both directions, including “tomorrow, sorry, day after tomorrow” and “day after tomorrow, sorry, tomorrow”.
- **Valid short corrections are no longer rejected.** When the raw transcript contains a spoken correction, the Default validator now allows the model to delete the abandoned clauses and return a concise final sentence. It still rejects empty or heavily truncated replies.
- **Regression coverage for both reported transcripts.** Added tests for the installed transcript that was wrongly rejected and for the related transcript where the model had selected the abandoned date. The real Qwen2.5 1.5B model now returns the expected sentence for both.

---

## [1.3.2] - 2026-12-30

### Fixed

- **Real LLM polish in every mode.** Default, Professional, Friendly, Casual and Technical now run on the selected on-device LLM. Default cleans the raw transcript directly; transformation modes run a model-backed cleanup pass and then apply their selected style prompt. There is no deterministic correction engine rewriting user text.
- **Stronger prompts across transformations.** Default, Professional, Friendly, Casual and Technical prompts now define correction handling, fidelity rules, punctuation, tone, and anti-hallucination constraints with compact examples. Ask AI, Voice Agent and translation prompts now use the same meaning-preservation and grounding rules.
- **Safer model output.** Replies are checked for empty or runaway text, invented framing, lost or invented numbers, unresolved correction markers, placeholder leakage and dropped facts. A rejected reply leaves the raw transcript intact instead of applying a heuristic rewrite.
- **Recommended polish model.** Qwen2.5 1.5B is now the recommended Local Polish model because it reliably resolved the tested spoken corrections. Qwen2.5 0.5B remains available as the lightweight option. No polish model is bundled with the installer.
- **Trailing paste space.** Auto-paste and streaming paste now place exactly one ASCII space after the final punctuation so another dictation continues in the same text field. Clipboard-only copies and history remain trimmed.
- **Honest Local Polish status.** Dashboard and provider settings now describe the selected model-backed engine and keep the model names, download state and readiness visible.

---

## [1.3.1] - 2026-12-30

### Fixed

- **Continuous macOS dictation.** Every hold now opens a fresh stream without racing the device monitor, and stopped native streams are fully retired before PortAudio can be rescanned or reopened.
- **Complete push-to-talk audio.** PortAudio probes, rescans, opens, and stops share one process-wide lock; a vanished default device is retried instead of surfacing as an intermittent `Error querying device -1`.
- **Hotkey ordering.** Option release and the next press are consumed immediately while ordered start, stop, and cancel requests run on a dedicated serial worker.
- **Audio diagnostics.** Capture logs now separate raw captured time, wall-clock hold time, and speech time after VAD, and PortAudio input overflow is visible at warning level.

### Changed

- macOS capture now defaults to the microphone's native 48 kHz rate (migrated from the old 16 kHz default). Speech processing still uses the model-native 16 kHz rate after a single anti-aliased resample. A 24 kHz test exposed CoreAudio stop stalls on resampled input, so it is intentionally not exposed as a preset.

---

## [Unreleased]

### Added - Ground Control 1.2 public macOS release

- **Ground Control identity.** Renamed the product, bundle, packages, worker binaries, assets, documentation, repository links, and landing page from the previous working name. Existing settings, history, and downloaded models migrate automatically on first launch.
- **New face mark.** Built the grounding-control face with VectorCraft: two Control-style eyes, a grounding rail, and a straight lower arrow smile. Added light, dark, and monochrome macOS menu bar variants plus a looping Rive animation.
- **Local model engines.** Added a runtime overview and persistent by-reference imports for Phonon, Whisper, Local Polish, llama.cpp GGUF, and Kokoro models.
- **Provider catalog.** Added official provider cards, verified endpoints, live model discovery, OpenCode Go subscription support, native Anthropic Messages support, and masked key storage.
- **Reliable macOS permissions.** Added stale-process detection, reliable restart guidance, and audio-stream abort recovery when PortAudio shutdown stalls.
- **Mac-first website.** Published the landing page on GitHub Pages with a macOS download CTA, Windows coming soon messaging, refreshed structured data, and a new social preview.
- **Cleaner dashboard.** Default dictation no longer shows a misleading Polish warming state because deterministic cleanup does not depend on the MLX tone model.

### Performance - faster hotkey delivery, MLX prefix cache and isolated profiling

- **MLX prompt-prefix KV cache.** Built-in tone prompts prefilled their shared instructions and one-shot example once, then copied the cached prefix for each rewrite. Isolated installed-model benchmark: cached generation **78 ms** versus **121 ms** for a full warm prompt, a **35.5% speedup** with identical output. Token-boundary mismatches fall back to the full prompt.
- **Hotkey scheduling.** Reduced bare-Option disambiguation from 28 ms to 20 ms and raised the dedicated macOS event-tap thread to user-interactive QoS. HTTP client and Accessibility pass-through behavior remain unchanged.
- **Adaptive clipboard restore.** Restored clipboard snapshots are cached by `NSPasteboard.changeCount`, so repeated dictations reuse the restored state until anything else changes the clipboard. Snapshots above 4 MB are not retained. Post-paste restore moved from 350 ms to 180 ms.
- **Silent VAD fast path.** Empty or below-threshold clips return immediately by RMS without loading or invoking Silero. Audible clips continue through the existing VAD path.
- **Smaller overlay renderer.** Removed the unused Framer Motion provider from the overlay and overlay-menu entry points. Overlay chunks remain about 5.9 KB and 4.5 KB.
- **MLX allocator cleanup.** The Phonon worker releases freed Metal buffers after speech and polish requests while keeping model weights and the prompt KV cache live. After running every tone mode, worker RSS settled around **382 MB** instead of retaining most of the transient allocator arena.
- **Fast development checks.** Added `scripts/macos/dev-check.sh` with narrow hotkey, config, correction, clipboard, VAD, overlay and renderer scopes. `scripts/macos/perf-smoke.py` measures first/warm installed dictation and every correction mode. `scripts/macos/benchmark-mlx-polish.py` benchmarks cached versus full MLX prompts in isolation.
- **Final measurements.** Installed dictation: first **255 ms**, warm **167 ms**, Default polish **1 ms**. Default correction **2 ms**. Cached tone rewrites measured **158–176 ms Professional**, **243–279 ms Friendly**, **158–169 ms Casual**, **200–262 ms Technical**. Full installed auto-paste test completed in **582–810 ms** including STT and clipboard work, pasted the corrected sentence into TextEdit, and restored the original clipboard. A punctuation-heavy synthetic transcript (`Uh. So … Thursday, sorry. I mean, Friday`) was also verified end-to-end as `The meeting is on Friday at 3 pm.`
- **Verification.** **2,224 backend tests**, **812 desktop tests**, **42 Rust tests**, TypeScript and ESLint all pass. App bundle remains 797 MB; final DMG is about 356 MB after the overlay renderer trim.

### Fixed - floating overlay input and first-dictation latency

- **Floating indicator clicks and drags on the first press.** The macOS overlay now sets `acceptFirstMouse: true`, is permanently non-focusable, and captures pointer events only on the five-bar control. It no longer activates Ground Control or leaks the first press to an app underneath. Verified on the installed app: a 180×90 pt drag moved the window exactly 180×90 pt.
- **First transcription no longer competes with the polish model.** Default cleanup is deterministic, so the MLX tone model is no longer loaded at startup. The 0.5B model warms only when a tone/custom mode is selected and releases again when returning to Default. Fresh installed-sidecar timings for the same 3.45 s utterance: first 284 ms, second 168 ms, third 161 ms, with Default polish 1 ms and correction-model memory unloaded throughout.
- **More faithful spoken corrections.** Added conservative handling for “No, not X, Y”, “Okay, not X, around Y”, repeated time confirmations and pronoun restarts. Default now resolves the real recorded examples to “Let's meet today at 5 o'clock.” and “Let's do it today around 8 pm. I will be ready to do this.” in 4–22 ms.
- **Safer tone rewrites.** Tone output is rejected if it invents email greetings/sign-offs, placeholders, drops numeric or acronym facts, or loses too much source content. Rejected rewrites fall back to deterministic cleanup instead of pasting corrupted or raw filler text.

### Changed - final native macOS polish and latency pass

- **Option hold is genuinely bare-Option and global.** Replaced the passive keyboard tap with an Accessibility-authorized pass-through event filter and a 28 ms disambiguation window. Input Monitoring is no longer needed. A prewarmed HTTP client keeps the first hold-to-talk response close to later ones; measured backend state changed 69–84 ms after a warm trigger and 140–171 ms on the first event of a process.
- **Default cleanup is instant and faithful.** Default mode resolves spoken corrections, fillers, repeated words, common times and sentence punctuation deterministically in single-digit milliseconds. It cannot hallucinate content and does not wake an LLM. The 0.5B MLX model is reserved for Professional, Friendly, Casual, Technical and custom rewrites.
- **Fast default polish model.** The 0.5B official MLX snapshot is now the Apple Silicon default (275 MB, Apache-2.0); the 1.5B snapshot remains the optional higher-quality download. One-shot built-in prompts replaced verbose legacy prompts. Measured warm rewrite latency on M1: Professional 252 ms, Friendly 418 ms, Casual 298 ms, Technical 415 ms; 0.9–4.1 s regressions are gone.
- **Installed-app text delivery verified.** A synthesized private WAV ran through the actual installed sidecar's VAD → Phonon 2.5 → polish → paste path with no speaker playback. A 3.45 s utterance completed in 804 ms including a 300 ms test-only stuck-modifier wait; STT was 390 ms and default polish was 0 ms. The transcript appeared in TextEdit and the prior clipboard value was restored after auto-paste.
- **Clipboard/Quartz warm-up.** AppKit and Quartz are loaded in a background thread while the speech model warms, removing a ~1.2 s first-paste import spike. A gated local `/api/system/simulate` diagnostic (`GROUNDCONTROL_ENABLE_SIMULATION=1`) supports installed-sidecar end-to-end tests without playing sound.
- **Floating indicator positioning fixed.** Added the missing `core:window:allow-set-position` capability and replaced unreliable DOM `screenX/Y` math with OS physical cursor positions from Tauri. Idle bars remain completely static; pointer movement uses one in-flight physical-coordinate update at a time.
- **Native Apple UI across every primary screen.** Dashboard, Ask AI, Voice, Models, Transformations, History, Settings, Translation and AI Provider now share grouped inset rows, SF typography, monochrome icons, compact hierarchy and a single translucent material. Removed emoji cards, gradient hero panels, dashed grids and the old rotating/drifting Voice Agent effects.
- **Provider default bug fixed.** The persisted default `llama_cpp` provider was missing from the dropdown, leaving it blank. AI Provider now includes `llama.cpp (local GGUF)` with a GGUF path field.
- **Sidebar decluttered.** AI Providers, Audio & Mic and Translation live behind a compact More disclosure; Productivity and Developer diagnostics remain reachable from Settings → Advanced and About remains on the version link. The disclosure now collapses when navigating away.
- **Crash-safe and quiet.** No system beep is played on macOS, the Event Tap returns `Keep` for every event, and all 812 desktop tests, 2,209 backend tests and 41 Rust tests pass.

### Added - Local Polish, five-bar voice meter and Detta-inspired dark glass

- **Local Polish (on-device small model).** A separate, optional correction category. On Apple Silicon it runs **Qwen2.5-Instruct 4-bit MLX** inside the already-bundled Phonon worker - no second runtime, ~0.9 s load and about **0.4–0.5 s warm** for a short sentence. Windows uses the official GGUF builds through `llama-cpp-python`. It fixes filler words, repeated words, punctuation, explicit spoken self-corrections and applies Default / Professional / Friendly / Casual / Technical tone modes without any API key or general LLM setup
- **On-demand official model downloads.** Apple Silicon pins `mlx-community/Qwen2.5-1.5B-Instruct-4bit` (default, 878,497,944 bytes) and `mlx-community/Qwen2.5-0.5B-Instruct-4bit` (ultra-light, 287,926,944 bytes), all Apache-2.0 with per-file SHA-256 verification. Windows pins the official `Qwen/Qwen2.5-*-Instruct-GGUF` Q4_K_M files. No correction weights ship in the installer or DMG; the app stays about 796 MB and the DMG about 355 MB
- **Smart Corrections card** on Transformations with a single on/off switch and model status; **Local Polish** model cards on Models with Download / Delete / progress; Dashboard footer shows `Polish On/Off` (or `Get Polish model`) and pinned text transformations when Polish is available without the general LLM
- **New `corrections` settings section** (`enabled`, `model_id`, `temperature`, `max_tokens`) with defaults `enabled=True`, `temperature=0.0`; turning it off unloads the local model, turning it on warms it in the background
- **`GET /api/corrections/status` and `POST /api/corrections/process`** for status and local test runs; `python -m groundcontrol.simulate --polish` now exercises VAD → Phonon → Local Polish → clipboard/paste offline with synthesized private audio
- **Five-bar voice meter.** The floating overlay and Dashboard control render five white rounded **CSS bars** in a smaller black glass capsule (overlay pill 54×38 px; overlay window 60×44 px). Idle is completely static, recording bars react to live `vad_result` levels, processing scans, speaking reacts to agent voice levels, and done/skipped states have distinct feedback. Compositor-only transforms with no SVG filters keep the idle overlay effectively free; reduced-motion is respected
- **Seamless sidebar + content panel.** The sidebar now shares the charcoal glass background without a hard divider, and the main page sits in a large rounded translucent panel with a hairline border, matching Detta’s blended desktop layout
- **Detta-inspired dark glass.** Near-black charcoal surfaces, neutral hairline borders, white typography, lime `#C9EC5C` signal accents for active/live/POLISH states, neutral switches and calmer panels over the existing native frosted glass
- **Research record.** Real Detta 1.1.5 screenshots of the Polish and Models cards (Phonon-2.5-English and Gluon-2) and the official OG/pill assets are stored under `docs/research/assets/detta/`; findings and benchmark results are in `docs/research/detta-and-local-polish.md`

### Fixed - Settings crash, overlay right-click and Metal shutdown

- **Settings no longer crashes on open.** Removed the optional Automation/System Events probe that called `AEDeterminePermissionToAutomateTarget` from a background thread; macOS trapped with `EXC_BAD_ACCESS` in AppleEvent code. The macOS permissions card and API now report the four real permissions (Microphone, Accessibility, Input Monitoring, Screen Recording)
- **Right-click on the floating overlay always works.** The context menu opens even with no pinned transformations and shows a clear empty state with an **Open Ground Control** action; pinned text modes are enabled when either Local Polish or the general LLM can run them, while Ask AI and Voice Agent still require the general LLM
- **Clean llama.cpp Metal exit.** `GGML_METAL_NO_RESIDENCY=1` is set before Metal model load and the Local Polish runtime is unloaded during API shutdown, preventing `ggml_metal_rsets_free` SIGABRT crash reports when the sidecar quits
- **Non-blocking first dictation.** If a dictation finishes before the correction model is warm, the raw transcript is pasted immediately and the model completes warming on a background thread
- **Conservative self-correction pre-pass.** Clear phrases such as `to John, no wait, to Sarah` and `3 pm, no wait, 4 pm` are resolved before the small model runs; ambiguous corrections are left untouched

### Added - Pixel-glass identity and instant macOS launch

- **Phonon 2.5 English is now the fresh-install default.** Its catalog entry, pinned archive, checksum, worker metadata and onboarding selection use `phonon-2.5-en`; the previous `phonon-2` stays selectable for compatibility
- **Apple Silicon MLX speech runtime.** macOS Phonon workers now bundle Fermion's MLX runtime and run Phonon 2.5 on Metal instead of failing in the CPU/oneDNN path. Packaged worker load time dropped from about 6.9 s to about 3.2 s; warm 4.6 s dictation decodes in about 0.2 s
- **Parallel packed-weight reader.** The worker decodes Fermion's independent five-value records concurrently and skips dense arrays that packed MLX loading discarded, with byte-for-byte identical records and a unit test pinning the format
- **Immediate launch path.** The Tauri shell spawns the backend before creating webviews, so Python startup and window construction run in parallel; on macOS the first WebSocket is reachable in about 2.2 s after launch and `/api/health` in under 1 s
- **CUDA probe fast path.** macOS skips the CTranslate2 CUDA probe entirely, removing the GIL stall from launch and system-info requests
- **Ground Control logo.** VectorCraft-built glass tile with two beveled Control-key eyes, a grounding stem and rail, and a straight lower arrow-smile. Rive adds breathing motion, a blink and arrow movement, with a monochrome macOS template version
- **Frosted macOS theme.** More transparent native glass shell with charcoal-violet tint, static glass atmosphere, Apple system typography, and refined glass panels/record control
- **Minimal dictation dashboard.** One focused microphone/transcript surface, a compact model/LLM status footer, and pinned transformations only when LLM cleanup is actually enabled; the 33-bar decorative waveform and permanent marketing copy were removed
- **Calmer navigation.** Four primary destinations (Dashboard, Models, Transformations, History), Settings, and a compact **More** disclosure for secondary tools; sidebar width reduced from 210 px to 192 px
- **Centered minimal toasts.** Notifications are now one neutral compact pill in a pointer-transparent fixed overlay, with no wide colored cards or progress strip
- **Silent dictation simulator.** `python -m groundcontrol.simulate --text … --paste --json` synthesizes a private voice file with macOS `say`, runs the production VAD → Phonon → clipboard/paste pipeline without playing sound, and reports model load, VAD, STT, total latency, WER and delivery booleans

### Fixed - macOS permissions and packaging

- **Stale Accessibility grant recovery.** Granting Accessibility now clears the bundle's stale TCC record before prompting, so an old toggle that still looked enabled cannot block the newly installed build
- **MLX Metal library lookup in the `.app`.** App post-processing restores PyInstaller's `libmlx.dylib` / `libjaccl.dylib` symlinks instead of flattening them, keeping `mlx.metallib` beside the resolved dylib and preventing the packaged worker's Metal initialization trap
- **Direct backend lifecycle.** The app now launches the sidecar directly, drains its port announcement on a reader thread and stops the process tree on quit/restart
- **Clipboard permission tests** inject the CoreGraphics permission result so keyboard delivery is tested without depending on the runner's TCC state
- **Notification layout shift.** A broad `.glass-shell > *` positioning rule was overriding the toast container's `position: fixed`, turning notifications into a third flex child and shifting the entire window/UI. The selector was removed, the overlay is centered/fixed, and a regression test pins the CSS and toast classes
- **Permissions after a rebuild.** The Grant action resets a stale Accessibility/Input Monitoring/Screen Recording TCC entry before prompting; sidecar post-event access and native Accessibility now report true on the rebuilt installed bundle
- **Apple Silicon worker size.** The macOS Phonon worker is MLX-only at build time, removing a redundant 451 MB PyTorch copy; the app bundle fell from 1.3 GB to 796 MB and the DMG from 533 MB to 351 MB

### Added - On-demand model downloads

- **No models ship in the installer.** Phonon 2.5 English, Phonon-2, Whisper tiny/base/small and Kokoro-82M are downloaded on demand from pinned upstream URLs with pinned sizes and SHA-256 digests; only the model the user chooses is fetched (Phonon archives are a single `.bps.tar.zst` unpacked and verified with the bundled `zstandard` support)
- **Per-PC compatibility checks.** `GET /api/models` now reports `compatibility` (`compatible` / `limited` / `unsupported` with plain-language reasons) using OS, CPU architecture, worker availability, RAM, free disk and optional CUDA GPU; `GET /api/system/capabilities` exposes the same profile
- **Model management UI.** Onboarding and **Speech Models** show Download / progress / Delete per model, refuse incompatible downloads, and list compatibility reasons; a new Voice section manages Kokoro-82M. `POST /api/models/{id}/download` starts only that model and returns its job ids; deleting a downloaded model keeps its catalog entry so it can be downloaded again
- Speech models now live under the managed models directory (`%LOCALAPPDATA%\Ground Control\models\speech\` on Windows, `~/Library/Caches/Ground Control/models/speech/` on macOS) and startup waits for the user to download one on a fresh install

### Added - macOS (Apple Silicon) port

- Native macOS support for **Apple Silicon** (macOS 12+): Tauri `.app` + `.dmg` build, menu-bar tray icon with left-click to open, standard macOS application menu, Dock reopen, and native traffic lights inset into the sidebar (custom Windows-style buttons are hidden on macOS)
- **Platform abstraction layer**: `groundcontrol/system/paths.py` resolves `~/Library/Application Support/Ground Control`, `~/Library/Caches/Ground Control` and `~/Library/Logs/Ground Control` when frozen, finds bundled models and workers inside the app bundle, and uses `bin/python` in development venvs
- **macOS system integration**: NSPasteboard clipboard adapter with `pbcopy`/`pbpaste` and AppleScript fallbacks (`_clipboard_macos.py`); Cmd+V paste; LaunchAgent start-on-login (`~/Library/LaunchAgents/com.groundcontrol.app.plist`); Core Audio device selection; `afplay` beep; `psutil`/`sysctl` system diagnostics reporting `macOS`
- **Hotkeys**: macOS default record hotkey is **Option + Space** (`alt+space`, avoiding Spotlight and input-source conflicts); `cmd` is accepted as a hotkey modifier; the UI records Cmd/Option and renders macOS key names (`Cmd`, `Option`, `⌘`-style labels)
- **macOS permissions UX**: new `GET /api/system/permissions` (Accessibility via `AXIsProcessTrusted`, Screen Recording via `CGPreflightScreenCaptureAccess`), a permissions checklist in **Settings → General** and onboarding with buttons that open the exact System Settings pane (`open_privacy_settings` Tauri command), and platform-aware hotkey labels throughout the UI
- **Workers on macOS**: Kokoro-82M TTS voice worker and Phonon-2 worker run natively; `scripts/macos/` provides `check-toolchain.sh`, `setup-phonon-dev.sh`, `fetch-phonon-model.sh`, `fetch-kokoro-model.sh`, `build-sidecar.sh`, `build-workers.sh`, `build-app.sh` and `dev.sh`
- **macOS packaging**: `tauri.macos.conf.json` (`app` + `dmg` targets, entitlements, `Info.plist` usage descriptions, `macOSPrivateApi` for the transparent overlay), macOS PyInstaller specs (platform-aware pynput backends, psutil/osx, PyObjC hidden imports, foreign-binary filtering for fermion), ad-hoc signing, Unix process-tree termination when quitting
- **CI**: `backend-macos` and `desktop-macos` GitHub Actions jobs; documentation in [docs/MACOS.md](docs/MACOS.md)

### Fixed - macOS

- **CORS for the macOS WebView**: `tauri://localhost` (the Tauri 2 origin on macOS) was missing from the default `allowed_origins`, so every `fetch()` from the app was blocked while WebSockets still connected - the UI showed "Failed to connect to http://127.0.0.1:8741/..." and "No speech models found", and body-less `POST`s such as `/api/recording/start` still executed on the backend. The origin was added to the defaults and covered by tests
- **macOS permission prompts**: the Accessibility and Screen Recording panes only list apps that have requested access, so Ground Control was missing from both lists. The permissions card now has **Grant…** buttons that trigger the real system prompts (`AXIsProcessTrustedWithOptions` with prompt / `CGRequestScreenCaptureAccess`) from the app bundle and open the matching System Settings pane
- **Recheck and restart**: the permissions card reads status from the app process (`mac_permission_status` Tauri command) as well as the sidecar endpoint, shows a spinner while rechecking, and offers a **Restart** button when Accessibility is granted but the running backend has not picked it up yet (macOS caches trust per process; the hotkey listener checks once at startup)
- **Microphone permission detection and prompt**: the permissions card now reports the real Microphone authorization (`AVCaptureDevice authorizationStatusForMediaType:` in the app process: **Granted**, **Not granted**, or **Not requested yet**) instead of always "Prompted when recording", and has a **Grant…** button that shows the system Allow / Don't Allow alert (`requestAccessForMediaType:completionHandler:`). The card no longer fails to detect a granted Microphone or asks again unprompted
- **Permissions survive rebuilds**: ad-hoc signed builds now carry identifier-only designated requirements (`com.groundcontrol.app` plus `.backend`, `.phonon-worker`, `.voice-worker` for nested binaries) instead of cdhash-based ones, so macOS TCC grants for Accessibility, Screen Recording and Microphone remain valid after rebuilding the app. Developer ID builds are unchanged
- **Stale grants**: macOS pins each permission to the app's code signature, and rebuilds previously changed it - the System Settings toggle could still look on while the new build was not trusted. **Grant…** now clears the app's stale TCC entry (`tccutil reset`) before prompting so the current build is registered, and the card explains this
- **Live hotkey reload**: new `POST /api/hotkeys/reload` endpoint restarts the pynput listener without relaunching the app; **Recheck** calls it once Accessibility is granted so the hotkey works without a restart when macOS applies the grant immediately
- **Start on login on macOS**: the LaunchAgent now points at the bundle's main executable resolved from `Contents/Info.plist` (`Contents/MacOS/groundcontrol`) instead of the sidecar binary

### Changed - Open-source rebrand

- The project is now **Ground Control**. Every package, module, binary, app identifier, environment variable, data directory and document uses the new name (`groundcontrol`, `@ground-control/desktop`, `com.groundcontrol.app`, `GROUNDCONTROL_*`, `%APPDATA%\Ground Control\`)
- Released under the **MIT License**; README, landing page, About page and docs now describe the open-source project
- Ground Control face mark built with **VectorCraft CLI** in `assets/brand/`; the looping **Alive** animation is rendered with **Rive CLI** in `assets/brand/rive-ground-control/`
- All app icons, Windows installer banners, README, landing page assets and social cards regenerated from the new logo
- Removed all internal/company branding, private links and organization-specific tooling; releases and issue tracking now use GitHub (`https://github.com/GautamVhavle/Ground-Control`)
- Release scripts publish to GitHub Releases with the GitHub CLI (`gh`); `.github/workflows/pages.yml` deploys the landing page to GitHub Pages
- macOS support added to the roadmap (now implemented in the macOS port entry above)

---

## [1.3.0] - 2026-12-30

### Added - production updates and optional Apple polish

- **Background software updates.** Ground Control checks signed GitHub Releases after launch and every six hours, downloads and verifies a newer release automatically, and waits for one click on **Restart to update**. Settings includes manual checks, release notes, progress, automatic-check control, and retry states.
- **Safe update installation.** Staged archives use private permissions and a retained SHA-256 digest. Before replacing the app, Ground Control rehashes the archive, snapshots the database, SQLite WAL files, and imported-model manifest, stops the Python sidecar tree, installs the verified bundle, and relaunches. Only three recent backups are retained and model weights are never copied.
- **Signed macOS release pipeline.** Tagged releases build on Apple silicon, sign the final `.app.tar.gz`, generate and validate `latest.json`, enforce signed-version matching, and publish the DMG, archive, signature, and manifest to GitHub Releases.
- **Apple Foundation Models as Local Polish.** Eligible Macs running macOS 26 use Apple Foundation Models by default for correction of grammar, spelling, punctuation, and spoken self-corrections with no model download. Qwen2.5 MLX remains selectable as the fastest measured option. Local Polish engine selection now lives in AI Providers.
- **Measured polish comparison.** The fixed five-case benchmark measured Qwen2.5 0.5B MLX at 115.9 ms median and 193.1 ms p95 versus Apple Foundation Models at 516.6 ms median and 594.5 ms p95 on an 8 GB M1. Apple corrected every deliberate error test and handled one spoken self-correction better; Qwen remains faster.

### Fixed - paste reliability, responsive voice meter, and page frames

- **Auto-paste now runs in the main app process.** The Python sidecar copies the transcript and defers Command+V to the Tauri shell, which owns the macOS Accessibility grant. This removes nested-helper permission confusion and unnecessary post-transcription modifier delay.
- **The five-bar voice meter updates at 20 Hz.** VAD sampling runs twice as often, the smoothing window reacts faster, and compositor-only bar transitions are shorter while idle remains completely static.
- **Translation no longer spins forever.** Load failures and disconnected settings now show an accessible retry panel inside the standard page frame.
- **One consistent content frame.** Primary pages now share a 900 px standard shell, aligned headers, and shared loading skeletons. History keeps its intentional wider scrollable frame.
- **Clearer Settings.** General settings are split into Application and Dictation Shortcuts groups, tabs use plain labels, and Software update has a dedicated card.
- **Single-page macOS Settings.** All preferences now live on one scrollable page. Redundant Enable LLM correction, Auto-copy, macOS Paste delay, and CUDA controls were removed from the Mac interface.
- **Reliable dictation recovery.** PortAudio stop and abort are bounded daemon operations. Hotkey requests have an eight-second limit, structured errors replace the generic microphone message, and optimized recording intents reconcile against the backend so the dashboard cannot stay stuck in Recording.
- **Short speech and intentional corrections.** Audible clips under 1.4 seconds bypass false Silero rejection, spoken time restatements are cleaned deterministically, and Default Local Polish uses the selected on-device LLM after warmup. Apple requests are bounded to 0.9 seconds with a warm Qwen or deterministic fallback.
- **AI Providers organization.** Apple Foundation Models, Qwen polish models, and cloud or local general providers are selected in one place. Ask AI, Voice Agent, and local-model dictation always show a clear local-model capability warning before continuing.
- **24-hour debug logs.** Developer diagnostics now merge recent rotating logs, filter by level and text, and copy the visible entries for faster support.
- **README and release docs.** The README now documents the update flow, Apple model eligibility, benchmark verdict, architecture, and development commands.

## [1.2.0] - 2026-11-02

### Added - Ground Control Voice Agent

- **Ground Control Voice Agent** transformation. Hold the hotkey, ask out loud, and the answer is **spoken back** with local, streaming Kokoro-82M text-to-speech (8-bit quantised, CPU, fully offline). Nothing is pasted in this mode
- Speech starts while the answer is still being generated: LLM tokens are split into geometrically growing chunks that the voice worker synthesises while the previous chunk plays
- Conversation memory: the last 5 exchanges (1–10, configurable) are sent back as context and kept in SQLite (migration `0004_agent_turns`). A new conversation starts after 30 idle minutes or on request
- Barge-in: pressing the hotkey, the cancel hotkey, the Dashboard Stop button or the overlay stops the agent at once
- Hero card at the top of Transformations with settings for:
  - system prompt (friendly default, reset);
  - voice picker with preview (41 voices; English plus beta languages);
  - speed, volume, answer length;
  - memory length and idle reset;
  - context toggles, output device and captions
- Dashboard playback widget (top right) with a level-reactive orb, live captions, Stop, Replay, Copy answer and New conversation. The overlay gains _thinking_ and _speaking_ states (click to stop)
- **Screenshots, images and documents as context for Ask AI and the Voice Agent:** copy text, take a screenshot (Win+Shift+S) or copy files in Explorer (images, text/code, PDF, DOCX) before asking. Images go to vision-capable models (Azure OpenAI, OpenAI-compatible, LM Studio, Ollama). If a model refuses images, the question is retried without them
- Streaming chat API for every LLM provider (`stream_chat`, SSE/NDJSON), with automatic `max_completion_tokens`/temperature adaptation for newer OpenAI/Azure models
- The Voice Agent opens the LLM connection while you are still speaking and keeps it alive for two minutes. Against Azure OpenAI this cut the time to the first token from about 2.8 s to about 1.0 s. A short length reminder next to the question keeps spoken answers short even when a screenshot is attached
- `/api/agent/*` endpoints and `agent_*` / `voice_engine_status` WebSocket events (see `docs/API.md`)
- `scripts/fetch-kokoro-model.ps1` stages and verifies the TTS model. `python -m groundcontrol.voice --say "…"` speaks text through the voice worker for development

### Changed

- onnxruntime is upgraded to 1.31 (Kokoro runs about 3.8× faster than on 1.27; Silero VAD is unchanged)
- Recording start/stop/cancel now has a single implementation (`RecordingController`) shared by the hotkeys and the REST API
- The text-to-speech engine runs in a separate, supervised voice worker process
- The installer now ships the voice worker (kokoro-onnx, espeak-ng) and the Kokoro-82M model (~110 MB). The GPL-3.0 phonemizer/espeak-ng components live only in that separate program, with licence texts and a source offer next to it and in About

### Fixed

- The Ask AI clipboard "freshness" window measured the capture time instead of the copy time, so it never filtered anything. Context is now a background snapshot taken at record start
- Whisper mode's gain boost was only applied to recordings started from the UI, not from the hotkey
- The backend `uv.lock` resolves again (resolution is limited to Windows)

---

## [1.1.0] - 2026-10-31

### Added

- Initial project structure: Tauri 2 shell + React 19 frontend + Python 3.12 FastAPI backend
- Audio capture and VAD (Voice Activity Detection) pipeline
- Whisper-based local speech transcription
- Hotkey-triggered recording (global, configurable)
- Transcript history with search and export
- Settings UI: model selection, hotkeys, audio device, output format
- System tray integration with quick-access menu
- Clipboard auto-copy of transcripts
- Plugin system scaffold
- LLM post-processing support (disabled by default, fully offline without it)
- Dark-only UI with Tailwind CSS + shadcn/ui component library
- Background model loading: the app and API are ready before the speech model; `/api/health` reports `speech_model` (`idle`, `loading`, `ready`, `error`) and the Dashboard shows "Loading model…". A dictation made while the model loads waits up to 30 s, then is skipped with reason `model_loading` or `model_error`
- Warm-up inference after every speech model load, so the first dictation is not slower than later ones
- `GET /api/history/stats` returns aggregated transcript statistics; the Productivity page uses it instead of fetching 200 rows
- `speech.beam_size` setting (API only; `null` = automatic: 1 on CPU, 5 on CUDA)
- Page-level error boundary with a retry action around lazily loaded pages
- Phonon-2, an English-only on-device speech model, runs in its own isolated worker process. Its weights are bundled with the installer. It is the default speech model on fresh installs only: existing users keep their current model. If the worker is unavailable, Ground Control falls back to Whisper Small automatically and shows a toast
- The speech model and the speech-to-text latency are logged for every transcription
- History shows the model that actually ran and the speech-to-text latency. Migration `0003_transcript_stt_latency` adds `transcripts.stt_latency_ms`, and the JSON and CSV exports include it. The Dashboard shows the model and latency of the last transcription
- The app version is shown in the sidebar, on the About page and in Settings
- A warning appears when the selected language is not English while Phonon-2 is the active model
- Licences & attributions on the About page: Phonon-2 (CC-BY-4.0), fermion-research (Apache-2.0) and PyTorch (BSD)
- Settings opens the GitHub releases page in the default browser for manual download and installation; update checks and installation are not performed in-app
- `scripts/set-version.ps1` sets or verifies (`-Check`) the version in every file that carries it
- Desktop shell opens the GitHub releases page through the Tauri opener plugin (Rust only, no webview permissions)
- The shell stops the sidecar and the Phonon worker on every exit path and no longer restarts the sidecar while the app is exiting

### Changed

- Voice activity detection runs on the Silero ONNX model bundled with faster-whisper instead of PyTorch
- GPU detection uses ctranslate2 and `nvidia-smi` and is cached. The About page now reports the GPU name and VRAM on NVIDIA machines
- Bundled tiny, base and small speech models are int8_float16 CTranslate2 weights. The engine picks the compute type from the stored weight dtype (CPU int8, CUDA int8_float16 or float16); downloaded float16 models are unchanged
- The pipeline honours the VAD enabled and sensitivity settings and pads speech segments by 200 ms
- Audio at other sample rates is resampled with one shared anti-aliased resampler
- Pasting waits for the hotkey modifiers to be released, then honours `paste_delay_ms` (default 50 ms)
- One transcription runs at a time, shared by the hotkey and `/api/recording/stop`. The result is broadcast before it is saved, and the hotkey path now streams segments like the route
- Hotkey callbacks run on a worker thread instead of the keyboard-hook thread
- WebSocket broadcasts are sent concurrently with a 1 s per-client timeout; VAD level events are throttled to about 10 per second
- Application logs are no longer written to the SQLite database; the rotating log file is written asynchronously at the level set in `advanced.log_level`
- Productivity word count covers all transcripts (it previously counted only the 200 most recent) and counts empty text as 0 words
- `PATCH /api/settings`, model import and several other routes no longer block the event loop
- History import is atomic: it commits once, and a failure imports nothing
- LLM providers reuse one HTTP client; Ollama requests keep the model loaded for 30 minutes; llama.cpp uses chat completion
- Audio device listing is cached and no longer re-initialises PortAudio while a stream is active
- Dashboard shows "System degraded" only after a lost connection or a failed or restarting backend
- Splash screen closes as soon as the backend is ready (0.8 s minimum, 5 s maximum)
- Tauri: production Content-Security-Policy, and a release profile with LTO, `opt-level = "s"`, `panic = "abort"` and stripped symbols
- Frontend: pages other than the Dashboard are lazy-loaded, Framer Motion is loaded through `LazyMotion`, queries use a 30 s `staleTime` and duplicate polling was removed, and the overlay windows use lean entry points
- The installer is MSI-only and installs per machine, requiring UAC/admin approval. Existing per-user NSIS users must uninstall NSIS manually; AppData is preserved. The MSI bundles the Phonon worker and the Phonon-2 model

### Removed

- PyTorch, `torchaudio` and `silero-vad` dependencies
- `aiosqlite` dependency (the database layer uses `sqlite3`)
- SQLite `logs` table (migration `0002_drop_logs_table`; existing log rows are discarded)
- The shell execute permissions (`shell:allow-open` and sidecar spawn remain)
- The "Coming Soon" Whisper Medium and Whisper Large v3 placeholders, and the `is_coming_soon` field of `GET /api/models`

### Fixed

- The installed (frozen) backend never used the GPU; CUDA DLLs are now found and the build falls back to CPU/int8 when they are missing
- Overlay WebSocket reconnected after being stopped, and reconnected twice under React StrictMode
- `build-sidecar.ps1` copied the bundled models twice into a nested directory, doubling their size
- Listing audio devices during a recording could disturb the active stream and the console log

### Performance

- Bundled speech models: 704.3 MB to 357.7 MB, CPU model load 1.3 to 2.8 times faster, identical word error rate on 12 test clips (CPU and CUDA)
- `import ctranslate2`: 1.96 s to 0.32 s; backend idle RSS 849 MB to 699 MB; sidecar bundle without the NVIDIA runtime 1,327 MB to 953 MB
- Dev start to `/api/health` 200: 5.03 s to 1.57 s; speech model loaded about 3.0 s after start, no longer blocking startup (was about 5 s)
- First CUDA transcription 1.64 s to 0.84 s (3 s synthetic clip), thanks to the warm-up
- Transcription latency, `small`, 5 to 6 s clip (median of 5): about 1.2 times faster on CPU (5.88 s to 4.92 s in one run) and 0.84 s to 0.64 s on CUDA
- Logo asset: 1.68 MB to 21.8 KB
- Overlay window JS and CSS: 374.8 kB to 292.1 kB; eager JavaScript at startup about 650 kB to about 440 kB
- Dashboard background animation no longer applies a blur filter per frame (1,080 to 0 per second), is capped at 30 fps and pauses when the window is hidden

---

## [0.1.0] - 2026-07-04

[Unreleased]: https://github.com/GautamVhavle/Ground-Control/compare/v1.8.1...HEAD
[1.8.1]: https://github.com/GautamVhavle/Ground-Control/releases/tag/v1.8.1
[1.8.0]: https://github.com/GautamVhavle/Ground-Control/releases/tag/v1.8.0
[1.7.0]: https://github.com/GautamVhavle/Ground-Control/releases/tag/v1.7.0
[1.6.0]: https://github.com/GautamVhavle/Ground-Control/releases/tag/v1.6.0
[1.5.0]: https://github.com/GautamVhavle/Ground-Control/releases/tag/v1.5.0
[1.4.0]: https://github.com/GautamVhavle/Ground-Control/releases/tag/v1.4.0
[1.3.3]: https://github.com/GautamVhavle/Ground-Control/releases/tag/v1.3.3
[1.3.2]: https://github.com/GautamVhavle/Ground-Control/releases/tag/v1.3.2
[1.3.1]: https://github.com/GautamVhavle/Ground-Control/releases/tag/v1.3.1
[1.3.0]: https://github.com/GautamVhavle/Ground-Control/releases/tag/v1.3.0
[1.2.0]: https://github.com/GautamVhavle/Ground-Control/releases/tag/v1.2.0
[1.1.0]: https://github.com/GautamVhavle/Ground-Control/releases/tag/v1.1.0
[0.1.0]: https://github.com/GautamVhavle/Ground-Control/releases/tag/v0.1.0
