# TinyASR Engine and Models Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Telegram TinyASR as a complete isolated speech engine, expose every officially active TinyASR pack, and redesign the Models page into a calm, searchable catalog that makes provider, runtime, hardware, language, pack, install state, and compatibility obvious.

**Architecture:** Vendor the pinned Apache-2.0 TinyASR Rust crate, build it as a macOS dynamic library, and call its C API from a new isolated PyInstaller worker through typed `ctypes` bindings. Add a `tinyasr` model type to the catalog, registry, installer, compatibility checks, speech router, and Models UI. Keep all 37 packs as four verified gzip files so installed footprint stays tiny and temporary uncompressed files are deleted immediately after load.

**Tech Stack:** Rust, C ABI, Python 3.12, ctypes, PyInstaller, FastAPI, React 19, TypeScript, Tailwind, Radix Dialog, Playwright.

**Spec:** `docs/research/tinyasr-engine.md`

## Global Constraints

- Keep Phonon 2.5 English as the default and onboarding speech model.
- Do not bundle speech model weights, TinyASR packs, or helper model weights in the installer.
- Pin TinyASR source to GitHub commit `82df8aaa266baacd80f54f80459028dd24e55b31` and model files to Hugging Face revision `688bb321efd4609a4ff1378647faba0a6ce4e48e`.
- Use the 37 packs listed by the pinned `models.json`. Do not expose the unlisted `en-fa.tzf.gz` or the float32 fine-tuning checkpoints.
- Use exact language arrays from `models.json`. Never derive supported languages from a pack filename.
- Keep main macOS scope. TinyASR packs use `platforms=("darwin",)` in this release.
- TinyASR is CPU-only on Apple Silicon in this release. Phonon keeps Metal/MLX; Whisper keeps CPU with optional CUDA.
- Custom imports link in place and never copy or modify user files.
- No API keys, transcripts, downloaded models, dylibs, Cargo targets, or PyInstaller output in git.
- No em dashes in app copy, documentation, release notes, or commit messages.

## Review Focus

- A user downloads one pack and expects only one copy of helper files in that pack directory, about 37 to 46 MB total.
- A user imports a folder containing the whole 38-file upstream models directory and needs a clear message to import one pack folder at a time.
- A user loads a `fr-de` pack while the saved speech language is `en` and must see the compatibility warning plus a one-click language change.
- A user deletes an imported TinyASR model and expects the original files to remain untouched.
- A user selects Auto on a pack without tinylid installed and expects the first model language instead of a crash or an empty transcript.
- A malformed gzip, native load error, or native abort must fail inside the worker and never crash the sidecar.
- A search or filter must not hide installed or active models when it is cleared.

---

### Task 1: Pin the TinyASR catalog and research contract

**Files:**

- Create: `docs/research/tinyasr-engine.md`
- Create: `backend/groundcontrol/models/_tinyasr_catalog.py`
- Modify: `backend/groundcontrol/models/_types.py`
- Modify: `backend/groundcontrol/models/_catalog.py`
- Test: `backend/tests/unit/test_models.py`, `backend/tests/unit/test_model_compatibility.py`

**Interfaces:**

- Produces: `ENGINE_TINYASR = "tinyasr"` and `ModelType.TINYASR = "tinyasr"`.
- Produces: `tinyasr_catalog_entries() -> tuple[CatalogEntry, ...]` returning 37 entries with IDs `tinyasr-<pack>`.
- Produces: `tinyasr_pack_languages(stem: str) -> tuple[str, ...] | None` for official custom-import filename hints.

- [ ] **Step 1: Add failing catalog tests** asserting 37 TinyASR entries, unique IDs, exact pack language arrays, compressed file sizes, 64-character SHA-256 values, pinned Hugging Face URLs, and `requires_worker == "tinyasr"`.
- [ ] **Step 2: Add helper constants** with pinned gzip files: pack size and LFS SHA-256 from the Hugging Face tree, plus `silero_vad.onnx.gz` (`1,936,861`, `4f4fd094...`), `tinylid.bin.gz` (`3,797,996`, `40237963...`), and `tinypar.tpar.gz` (`714,826`, `cc84c450...`).
- [ ] **Step 3: Implement `_tinyasr_catalog.py`** with one immutable row per active pack. Each entry uses `dir_name=f"tinyasr-{pack}"`, `required_files` of the four gzip files, `languages` copied from `models.json`, `platforms=("darwin",)`, `min_ram_mb=1024`, `min_free_disk_mb=512`, `gpu_optional=False`, and `measure_size=True`.
- [ ] **Step 4: Add all entries** to `MODEL_CATALOG` and `_SPEECH_MODEL_IDS`. Keep the total speech count at 14 existing plus 37 TinyASR entries.
- [ ] **Step 5: Add compatibility tests** proving TinyASR is compatible on arm64 macOS when the worker is present, incompatible when the worker is missing, and unavailable on non-macOS.
- [ ] **Step 6: Run focused tests** with `.venv/bin/pytest backend/tests/unit/test_models.py backend/tests/unit/test_model_compatibility.py -q`.
- [ ] **Step 7: Commit** with `feat(models): pin Telegram TinyASR catalog`.

### Task 2: Vendor and build the pinned TinyASR native runtime

**Files:**

- Create: `native/tinyasr/Cargo.toml`, `native/tinyasr/LICENSE`, `native/tinyasr/UPSTREAM.md`, `native/tinyasr/src/**`, `native/tinyasr/include/**`
- Create: `scripts/macos/build-tinyasr.sh`
- Modify: `.gitignore` only if a new build path is not already ignored
- Test: build script syntax and real native build on this Mac

**Interfaces:**

- Produces: `native/tinyasr/target/release/libtinyasr.dylib` with C API version 10.
- Produces: `scripts/macos/build-tinyasr.sh` that runs `cargo build --release --manifest-path native/tinyasr/Cargo.toml --features c-api`.

- [ ] **Step 1: Copy only upstream source, headers, license, and crate manifest** from commit `82df8aaa266baacd80f54f80459028dd24e55b31`. Do not include the upstream `models/`, `train/`, or benchmark files.
- [ ] **Step 2: Add `cdylib`** to `[lib] crate-type` in the vendored `Cargo.toml`. Record this single local change in `UPSTREAM.md`.
- [ ] **Step 3: Add `LICENSE`** and verify it is Apache-2.0.
- [ ] **Step 4: Create `scripts/macos/build-tinyasr.sh`** with toolchain checks, `cargo build`, and `nm -gU` verification of `tinyasr_load_file`, `tinyasr_file_next`, and `tinylid_detect`.
- [ ] **Step 5: Run the script** and confirm a dylib under 2 MB is produced.
- [ ] **Step 6: Commit** with `build(tinyasr): vendor pinned native runtime`.

### Task 3: Build the isolated TinyASR worker

**Files:**

- Create: `backend/groundcontrol_tinyasr_worker/__init__.py`
- Create: `backend/groundcontrol_tinyasr_worker/_native.py`
- Create: `backend/groundcontrol_tinyasr_worker/_speech.py`
- Create: `backend/groundcontrol_tinyasr_worker/__main__.py`
- Create: `backend/ground-control-tinyasr-worker.spec`
- Create: `licenses/tinyasr/LICENSE`
- Test: `backend/tests/unit/test_tinyasr_worker.py`, `backend/tests/unit/test_tinyasr_native.py`

**Interfaces:**

- Produces: `resolve_native_library() -> Path` with env override, frozen `_MEIPASS`, and dev target lookup.
- Produces: `TinyAsrNative` typed methods for all C calls in `include/tinyasr.h` and `include/tinylid.h`.
- Produces: `TinyAsrSpeechModel.load(model_dir, threads)` and `transcribe_array_detailed(audio, *, language=None) -> Transcript`.
- Produces: `describe()` with `runtime="TinyASR 10 (Rust SIMD CPU)"`, `threads`, `languages`, and `pack`.

- [ ] **Step 1: Write failing layout tests** for compressed catalog folders, uncompressed custom folders, missing VAD, multiple `.tzf` files, and unknown helper files.
- [ ] **Step 2: Implement bounded gzip extraction** into `tempfile.TemporaryDirectory(prefix="groundcontrol-tinyasr-")`. Reject files larger than 128 MB while extracting. Delete the temporary directory in `finally` after native load.
- [ ] **Step 3: Bind the C API with explicit `argtypes` and `restype`** for version, load, para, threads, languages, file recognition, free, and tinylid calls. Release native handles deterministically in `close()` and `__del__`.
- [ ] **Step 4: Implement transcript assembly** from each `tinyasr_file_next` JSON array. Insert spaces only when `join` is absent/false. Preserve word timestamps and make one segment per returned batch.
- [ ] **Step 5: Implement language selection:** explicit setting wins; Auto with tinylid uses VAD-filtered complete-audio detection and accepts probability `>= 0.4`; Auto without tinylid falls back to the pack's first language. Always include the actual `language` in the returned transcript.
- [ ] **Step 6: Reuse `WorkerServer`** from `groundcontrol_phonon_worker.server`, with protocol additive fields from Task 4. Worker version uses `groundcontrol.__version__` metadata.
- [ ] **Step 7: Add PyInstaller spec** that bundles the dylib, `groundcontrol`, `groundcontrol_phonon_worker.server/protocol`, `groundcontrol_ipc`, and the Apache license, with no model files.
- [ ] **Step 8: Run unit tests** and build a dev worker with `.venv/bin/pyinstaller backend/ground-control-tinyasr-worker.spec --noconfirm`.
- [ ] **Step 9: Commit** with `feat(tinyasr): add isolated native speech worker`.

### Task 4: Extend the worker protocol and speech router for TinyASR

**Files:**

- Modify: `backend/groundcontrol_phonon_worker/protocol.py`
- Modify: `backend/groundcontrol_phonon_worker/server.py`
- Modify: `backend/groundcontrol/speech/_phonon.py`
- Create: `backend/groundcontrol/speech/_tinyasr.py`
- Modify: `backend/groundcontrol/speech/__init__.py`
- Modify: `backend/groundcontrol/system/paths.py`
- Test: `backend/tests/unit/test_phonon_engine.py`, `backend/tests/unit/test_phonon_worker_server.py`, `backend/tests/unit/test_tinyasr_engine.py`, `backend/tests/unit/test_paths.py`, `backend/tests/unit/test_speech.py`

**Interfaces:**

- Produces: optional `language` field in transcribe requests and responses.
- Produces: optional `languages` field in load responses.
- Produces: `resolve_tinyasr_worker_command() -> list[str] | None` and `resolve_tinyasr_native_library() -> Path | None`.
- Produces: `TinyAsrEngine(PhononEngine)` with engine ID `tinyasr`, label `TinyASR`, compute type `int4-simd`, and CPU-only validation.

- [ ] **Step 1: Add protocol tests** proving optional language/languages survive worker serialization and old requests without them still work.
- [ ] **Step 2: Extend `WorkerServer`:** pass `language` only when `getattr(model, "supports_language", False)`; add non-empty response `language`; add `languages` from `describe()` when present; call optional `close()` on a previous model before replacement.
- [ ] **Step 3: Generalize `PhononEngine` with class constants** for engine ID, label, compute type, and default language. Keep all existing Phonon messages and behavior unchanged.
- [ ] **Step 4: Send `language` in transcribe headers** when the hint is not empty or `auto`. Parse response language, otherwise use existing result-language logic. Store reported load languages for `supported_languages`.
- [ ] **Step 5: Implement `TinyAsrEngine` subclass** and register it in `_build_routing_engine` using command/env resolution.
- [ ] **Step 6: Add path resolver tests** for frozen macOS resource lookup, dev `.venv` plus `native/tinyasr/target/release/libtinyasr.dylib`, and missing worker/library cases.
- [ ] **Step 7: Run focused tests** for protocol, server, Phonon engine, TinyASR engine, paths, and speech routing.
- [ ] **Step 8: Commit** with `feat(speech): route and speak through TinyASR worker`.

### Task 5: Make TinyASR customs, compatibility, and capacity first class

**Files:**

- Create: `backend/groundcontrol/models/_tinyasr_profiles.py`
- Modify: `backend/groundcontrol/models/_registry.py`
- Modify: `backend/groundcontrol/models/_engines.py`
- Modify: `backend/groundcontrol/models/_compatibility.py`
- Modify: `backend/groundcontrol/models/_installer.py`
- Modify: `backend/groundcontrol/api/models.py`
- Modify: `backend/groundcontrol/api/routes/models.py`
- Modify: `backend/groundcontrol/api/routes/system.py`
- Test: `backend/tests/unit/test_tinyasr_profiles.py`, `backend/tests/unit/test_model_import_engines.py`, `backend/tests/unit/test_model_installer.py`, `backend/tests/unit/test_system_routes.py`

**Interfaces:**

- Produces: `detect_tinyasr_layout(path) -> TinyAsrLayout | None` with pack, vad, tinylid, and tinypar file names.
- Produces: `tinyasr_worker_available` on `SystemProfile` and `SystemCapabilitiesResponse`.
- Produces: engine metadata fields `provider`, `accelerators`, and `hardware` on `EngineInfo` and `EngineInfoResponse`.

- [ ] **Step 1: Add failing import tests** for compressed and uncompressed TinyASR folders, rejecting multi-pack folders and missing VAD, language hints for official filenames, and preserving original files after removal.
- [ ] **Step 2: Implement detector and registry validation.** Prefix automatic imported TinyASR IDs with `tinyasr-` when absent. Keep explicit IDs intact and preserve imported IDs across load and restart.
- [ ] **Step 3: Add installer test** asserting `tinyasr-en-ru-uk` enqueues four pinned jobs into `models/tinyasr-en-ru-uk` and becomes installed only after all four files exist at the pinned sizes.
- [ ] **Step 4: Add TinyASR engine metadata:** provider `Telegram`, runtime `Rust SIMD on CPU`, hardware `CPU only`, formats include compressed or uncompressed single-pack folders, worker `tinyasr`, `available` from the path resolver.
- [ ] **Step 5: Extend compatibility and system capability APIs** with TinyASR worker availability and responses.
- [ ] **Step 6: Run focused model, import, installer, engine, compatibility, system route, and API type tests.**
- [ ] **Step 7: Commit** with `feat(models): support TinyASR imports and compatibility`.

### Task 6: Expose catalog metadata needed by the Models dashboard

**Files:**

- Modify: `backend/groundcontrol/models/_types.py`, `backend/groundcontrol/models/_registry.py`
- Modify: `backend/groundcontrol/api/models.py`, `backend/groundcontrol/api/routes/speech.py`
- Modify: `apps/desktop/src/types/api.ts`
- Test: `backend/tests/unit/test_models.py`, `backend/tests/unit/test_model_routes.py`, `backend/tests/unit/test_speech_routes.py`, frontend typecheck

**Interfaces:**

- Produces: `ModelInfo.provider` and `ModelInfoResponse.provider`.
- Produces: `EngineInfo.accelerators` and `hardware` through `/api/models/engines`.
- Produces: `SpeechEngineStatus.selected_language` showing the saved speech language when a model is loaded.

- [ ] **Step 1: Add failing API tests** for provider values on Phonon, Whisper, TinyASR, imported models, and engine hardware metadata.
- [ ] **Step 2: Populate provider metadata centrally** by engine and model family, not in 37 TinyASR entries. Persist provider for custom imports.
- [ ] **Step 3: Return engine accelerators and hardware descriptions** from `list_engines` so the UI never infers CPU, GPU, or runtime names from a tag string.
- [ ] **Step 4: Add `selected_language` to speech status** in `_build_status` using current settings, and update backend/frontend response types.
- [ ] **Step 5: Run backend model/speech/system route tests and desktop `tsc --noEmit`.**
- [ ] **Step 6: Commit** with `feat(api): expose model runtime and language metadata`.

### Task 7: Redesign the Models page around choices, not rows

**Files:**

- Create: `apps/desktop/src/lib/modelCatalog.ts`
- Create: `apps/desktop/src/components/models/EngineOverview.tsx`
- Create: `apps/desktop/src/components/models/ModelsToolbar.tsx`
- Create: `apps/desktop/src/components/models/ModelCard.tsx`
- Create: `apps/desktop/src/components/models/TinyAsrPackGrid.tsx`
- Create: `apps/desktop/src/components/models/ImportModelDialog.tsx`
- Modify: `apps/desktop/src/pages/SpeechModels.tsx`
- Create: `apps/desktop/public/models/telegram.svg` and update `NOTICE.txt`
- Test: `apps/desktop/src/test/lib/modelCatalog.test.ts`, `apps/desktop/src/test/pages/SpeechModels.test.tsx`

**Layout contract:**

```text
Models                                      [1.2 GB] [Phonon loaded] [Import]
Engine cards: Phonon | TinyASR | Whisper | Local Polish | llama.cpp | Voice
[Search models, languages, providers...]  [Speech | Polish | Voice]
[Provider] [Language] [Hardware] [Status] [Sort]                32 of 52

Fermion Research · Phonon                           7 models · Metal + CPU
+-----------------------------+ +-----------------------------+
| logo  Phonon 2.5 Multilingual | | logo  Phonon Nano            |
| [Default] [Installed]         | | [English]                    |
| 25 languages · Metal GPU      | | CPU fallback · 8.3 MB        |
| description                   | | [Load] [Delete]              |
+-----------------------------+ +-----------------------------+

Telegram · TinyASR                                  37 packs · CPU only
Popular 6 [pack cards]   [Show all 37 packs]  or all matching search results
```

- [ ] **Step 1: Add pure helper tests** for grouping by provider, extracting base language families, language variant labels, search across name/provider/engine/language/tags, filters for engine/provider/hardware/status, recommended ordering, and size sorting.
- [ ] **Step 2: Add Telegram official mark** from `https://telegram.org/img/t_logo.svg`; record source and trademark ownership in `apps/desktop/public/models/NOTICE.txt`. Map `tinyasr` to the Telegram mark.
- [ ] **Step 3: Build engine cards.** Distinct states are `Ready`, `Unavailable`, and `Ready with N models installed`. Show hardware and runtime. Clicking a card sets the engine/provider filter. Do not equate model installation with runtime availability.
- [ ] **Step 4: Build a compact toolbar.** Search, task segmented control (`Speech`, `Polish`, `Voice`), provider, language family, hardware (Any, CPU, GPU capable), status (All, Installed, Compatible), and sort (Recommended, Smallest, A to Z). Show result count and a Reset button only when filters are active.
- [ ] **Step 5: Build model cards.** Show provider logo, title, only meaningful badges, two-line description, hardware and language summary, size, and clear actions. Active card receives an inset blue tint. Warnings stay inside the card.
- [ ] **Step 6: Render speech by provider group.** Phonon and Whisper groups expand directly. TinyASR shows all matching packs when searching/filtering, otherwise six featured packs and a `Show all 37 packs` disclosure. Packs use a denser two-column grid with language names, size, compatibility, and actions.
- [ ] **Step 7: Add active language control.** When the active model is loaded and supports multiple languages, show a compact language select inside its card. Changing it calls `patchSettings({ speech: { language } })` and invalidates speech status. Include `Auto` when the engine supports language detection.
- [ ] **Step 8: Move import into a Radix dialog sheet.** Show engine selector, live format description, runtime status, hardware, path, optional name and ID, and clear note that files are linked in place. Disable submit until path is present or import is pending.
- [ ] **Step 9: Preserve empty, loading, download, load, unload, delete, compatibility, and error states** with accessible labels and `aria-live` result counts.
- [ ] **Step 10: Run Vitest and TypeScript checks.**
- [ ] **Step 11: Commit** with `feat(ui): redesign Models dashboard for multi-engine catalog`.

### Task 8: Make language selection work for every engine

**Files:**

- Modify: `apps/desktop/src/lib/languages.ts`
- Modify: `apps/desktop/src/components/LanguagePicker.tsx`
- Modify: `apps/desktop/src/components/speech/LanguageSupportWarning.tsx`
- Modify: `apps/desktop/src/pages/Settings.tsx`
- Test: `apps/desktop/src/test/lib/languages.test.ts`, `apps/desktop/src/test/components/LanguageSupportWarning.test.tsx`, `apps/desktop/src/test/pages/Settings.test.tsx`

- [ ] **Step 1: Add a language family helper** that maps `sr-Latn` to Serbian, `zh-Hans` to Chinese, `no-Bokmål` to Norwegian, and all regional or script suffixes to readable labels.
- [ ] **Step 2: Expand the picker** to accept optional `languages` from the active model. Show `Auto-detect` when the engine supports it, otherwise exact model languages. When no model is loaded, show the known speech language list. Keep the control compact and searchable with native select semantics.
- [ ] **Step 3: Update warning copy** from the Whisper-only wording to `This model does not support the selected language. Choose a supported language or another model.`
- [ ] **Step 4: Pass the active model languages and auto capability** from Settings and Models.
- [ ] **Step 5: Run Vitest and TypeScript checks.**
- [ ] **Step 6: Commit** with `feat(ui): support multilingual model language selection`.

### Task 9: Package, verify, and test the full stack

**Files:**

- Modify: `scripts/macos/build-workers.sh` (add TinyASR worker, `--tinyasr-only`, license copy, optional smoke)
- Modify: `scripts/macos/build-app.sh` (require and stage TinyASR worker, extend no-model check, sign executable)
- Modify: `scripts/macos/clean-local-build.sh` (remove `tinyasr-worker`, `native/tinyasr/target`)
- Modify: `apps/desktop/src-tauri/tauri.conf.json`, `apps/desktop/src-tauri/tauri.macos.conf.json`
- Modify: `.github/workflows/ci.yml` placeholder worker directories
- Modify: `backend/tests/unit/test_packaging_no_models.py`
- Test: `backend/tests/unit`, desktop Vitest, Playwright, landing, Rust, real frozen worker

- [ ] **Step 1: Update worker build and staging** so `build-workers.sh` compiles `libtinyasr.dylib`, runs PyInstaller, copies Apache-2.0 license, and stages `apps/desktop/src-tauri/tinyasr-worker`.
- [ ] **Step 2: Update Tauri resources and app staging** to include `tinyasr-worker`, verify no `.tzf`, `.tzf.gz`, `.tpar`, `tinylid.bin`, `silero_vad.onnx`, or existing model-weight extensions enter the bundle, and sign the worker executable with stable identifier `com.groundcontrol.app.tinyasr-worker`.
- [ ] **Step 3: Update cleanup and CI placeholders** for the new worker and Cargo target.
- [ ] **Step 4: Run real TinyASR worker smoke test** with the pinned `en-ru-uk` pack and existing fixture. Assert the transcript matches `Please send a quarterly report to the team before Friday afternoon.`, language detection returns `en`, and load plus decode stay fast.
- [ ] **Step 5: Run focused backend tests** for catalog, registry, installer, engine routing, TinyASR worker, protocol, models route, and speech route.
- [ ] **Step 6: Run full backend verification:** Ruff check, Ruff format check, Pyright, and full pytest.
- [ ] **Step 7: Run desktop verification:** TypeScript, ESLint, Vitest, and Playwright including new Models interactions.
- [ ] **Step 8: Run landing lint, tests, production build, and Rust cargo tests.**
- [ ] **Step 9: Commit** with `test(tinyasr): verify catalog, worker and Models flows`.

### Task 10: Release 1.8.0, install locally, and publish

**Files:** version files, `CHANGELOG.md`, `README.md`, `docs/MACOS.md`, `docs/DEVELOPMENT.md`, landing metadata and generated `landing-page/dist/**`, Graphify output.

- [ ] **Step 1: Bump every application version to 1.8.0** and update changelog with TinyASR engine, 37 packs, new Models dashboard, provider marks, and verified performance.
- [ ] **Step 2: Update README and Mac guide** with TinyASR engine, CPU-only runtime, all packs available on demand, custom import layout, and new Models controls. Keep Phonon 2.5 English as default.
- [ ] **Step 3: Update landing release metadata and generated `dist`**, including the 1.8.0 changelog entry.
- [ ] **Step 4: Build the frozen TinyASR worker, sidecar, all workers, the app, and the DMG.** Confirm the DMG remains below 450 MB.
- [ ] **Step 5: Install 1.8.0 to `/Applications/Ground Control.app`.** Verify `/api/health` reports 1.8.0, `/api/models` lists 37 TinyASR packs with languages and sizes, and `/api/models/engines` reports TinyASR ready with CPU-only hardware.
- [ ] **Step 6: Verify the real installed app.** Download one TinyASR pack through the installed app, load it, check speech status language support and TinyASR engine, run one real fixture transcription through the frozen worker, restore Phonon 2.5 English, and remove the downloaded test pack if the user should not be left with it.
- [ ] **Step 7: Capture a real Models page screenshot** and confirm the page is clean at desktop and narrow widths, with no clipping, overflow, or meaningless badges.
- [ ] **Step 8: Clean regenerated local build output** with `pnpm clean:local` while keeping the installed app.
- [ ] **Step 9: Refresh Graphify**, commit graph output separately, push the feature branch, open a PR, wait for all CI checks including E2E, security, and macOS, fix any failure, merge with a merge commit, delete the branch, and verify main CI and Pages.
- [ ] **Step 10: Tag `v1.8.0`**, wait for the signed release workflow, verify latest release assets and `latest.json`, and verify the live Pages deployment contains 1.8.0 and the TinyASR release note.
