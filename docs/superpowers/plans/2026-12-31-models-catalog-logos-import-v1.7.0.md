# Ground Control 1.7 Local Transcription Catalog, Logos and Import Plan

> **For agentic workers:** Execute task by task with TDD. Track completion in the ledger and mark steps here as they finish.

**Goal:** Expand the Models catalog with top local transcription models supported by the installed Phonon and Whisper runtimes, show original provider logos, and make custom Phonon and Whisper imports work across all supported model layouts.

**Architecture:** Keep the existing isolated Phonon worker, faster-whisper runtime and by-reference import registry. Pin every recommended model to official files, sizes and SHA-256 digests. Add a shared Phonon layout detector so catalog downloads, engine validation and the worker agree on Phonon-2/2.5, Nano and Phonon-1 directories without copying user models.

**Tech Stack:** Python 3.12, fermion-research 0.3.36, faster-whisper/CTranslate2, FastAPI, React 19, Vite, Playwright.

**Spec:** The user request to review and expand Models, include logos, and make custom model imports fully compatible.

## Global Constraints

- Mac is the installed validation target.
- Add only models the existing Phonon or Whisper engines can load.
- Keep Phonon 2.5 English as the default and onboarding model.
- Do not bundle model weights in the installer.
- Use official upstream repositories with immutable revisions and verified SHA-256 hashes.
- Custom imports link in place and never copy or modify user model files.
- Do not print or commit API keys or user data.
- No em dashes in user-facing text.

## Model Set

### Phonon

- Phonon 2.5 English, existing default.
- Phonon 2.5 Multilingual, 25 languages, 177.9 MB unpacked.
- Phonon-2, existing English five-value model.
- Phonon Nano, 8.7 MB English raw files with punctuation and capitals.
- Phonon-1 Micro, 331.2 MB English unpacked.
- Phonon-1, 454.5 MB English unpacked.
- Phonon-1 Big, 822.1 MB English unpacked.

### Whisper / faster-whisper

- Whisper Tiny, Base, Small, existing.
- Whisper Medium, CTranslate2 multilingual.
- Whisper Distil Large v3, English-only CTranslate2.
- Whisper Large v3 Turbo, multilingual CTranslate2 from the pinned dropbox-dash conversion whose weights match deepdml byte for byte.
- Whisper Large v3, multilingual CTranslate2, 8 GB RAM recommendation.

## Review Focus

- A user imports an unpacked Phonon-1 directory under an arbitrary folder name and the worker still selects the correct Fermion profile.
- A user imports Phonon Nano with only `phonon_nano.fmn` and `tokenizer.model`.
- A user imports an official folder named like a catalog model without an explicit ID and the registry avoids an ID collision.
- A large model is marked Limited or Not compatible based on RAM and free disk before download.
- Provider logos render cleanly in dark mode while remaining decorative for screen readers.

---

### Task 1: Pinned catalog metadata for Phonon and Whisper

**Files:**

- Modify: `backend/groundcontrol/models/_catalog.py`
- Test: `backend/tests/unit/test_models.py`, `backend/tests/unit/test_model_compatibility.py`

- [x] Add pinned catalog entries for Phonon 2.5 Multilingual, Phonon Nano, Phonon-1 Micro, Phonon-1 and Phonon-1 Big using the official `fermion-research==0.3.36` profile pins. Set Phonon-1 `dir_name` values to the exact Fermion profile directory names so local loading is recognized.
- [x] Add generic pinned `_faster_whisper_files` entries for Medium, Distil Large v3, Large v3 Turbo and Large v3 with official repository revisions, LFS hashes, small-file hashes, correct vocabulary filenames and RAM recommendations.
- [x] Tag Phonon 2.5 Multilingual and Whisper Large v3 Turbo as recommended alternatives while preserving Phonon 2.5 English as the only speech default.
- [x] Add tests asserting every catalog entry has valid names, unique IDs, pinned SHA-256 values, correct total sizes, expected languages, supported platforms and a source URL.
- [x] Update exact filter tests for 7 Phonon and 7 Whisper entries.
- [x] Commit: `feat(models): add top local transcription models to catalog`.

### Task 2: Shared Phonon layouts and compatible custom imports

**Files:**

- Create: `backend/groundcontrol/models/_phonon_profiles.py`
- Modify: `backend/groundcontrol/models/_registry.py`, `backend/groundcontrol/models/_engines.py`, `backend/groundcontrol_phonon_worker/__main__.py`
- Test: `backend/tests/unit/test_model_import_engines.py`, `backend/tests/unit/test_phonon_worker.py`

**Interfaces:**

- Produces: `detect_phonon_layout(path: Path) -> Literal["five-value", "five-value-25-en", "five-value-25", "nano", "micro", "audio6", "parity"] | None`.
- Produces: `prepare_phonon_model_dir(path: Path) -> Path`, returning the original path when Fermion recognizes it or a temporary profile-named symlink for an arbitrarily named Phonon 2, 2.5 or Phonon-1 directory.

- [x] Add failing registry tests for imports of Phonon Nano raw files and all three Phonon-1 layouts.
- [x] Add a failing worker loader test proving an arbitrarily named Phonon directory is passed to Fermion through a profile-named alias.
- [x] Add a failing registry test proving explicit catalog ID collisions fail clearly and automatic imports get a `-custom` suffix.
- [x] Implement shared layout detection using pinned filenames, manifest metadata, manifest size and safetensors shard totals from the official profiles.
- [x] Use the shared detector in `_validate_import_source`, update engine format copy, and call `prepare_phonon_model_dir` in the worker before `fermion.load_speech`.
- [x] Fix catalog ID collision handling for both engine-aware and legacy imports, and preserve custom IDs during speech load and startup restore.
- [x] Run focused model, worker and route tests plus ruff.
- [x] Commit: `fix(models): support Phonon-1 and Nano custom imports`.

### Task 3: Original provider logos and Models page review

**Files:**

- Create: `apps/desktop/public/models/fermion-research.svg`, `apps/desktop/public/models/openai-whisper.svg`, `apps/desktop/public/models/NOTICE.txt`
- Modify: `apps/desktop/src/pages/SpeechModels.tsx`
- Test: `apps/desktop/src/test/pages/SpeechModels.test.tsx`

- [x] Download the original Fermion Research brand SVG from `fermionresearch.com/images/brand/newlogo.svg` and OpenAI favicon SVG from `openai.com/favicon.svg`. Add a notice recording source URLs and trademark ownership.
- [x] Add a `ModelLogo` helper that renders the Fermion mark for `phonon` models and the OpenAI mark for `whisper` models, with the existing Lucide icon fallback. Place the dark Fermion mark on an adaptive light tile.
- [x] Review spacing, name hierarchy, badges, model descriptions, language warnings and action density with 14 transcription entries. Keep the existing Models layout and avoid new clutter.
- [x] Ensure every row exposes provider logo, model name, recommendation/default state, installed state, compatibility and actions without duplicating low-value tags.
- [x] Add component tests for Phonon logo, Whisper logo, fallback icon, custom imported Phonon/Whisper logos and dark-mode-safe classes.
- [x] Commit: `feat(models): show original Phonon and Whisper provider logos`.

### Task 4: End-to-end model coverage

**Files:**

- Modify: `apps/desktop/e2e/helpers.ts`, `apps/desktop/e2e/downloads.spec.ts` or add a dedicated model catalog spec
- Modify: `backend/tests/unit/test_model_installer.py` where needed

- [x] Add Playwright coverage showing recommended Phonon and Whisper models, provider logos, limited/unsupported messaging and custom import controls for Phonon Nano and Phonon-1 folders.
- [x] Add backend installer tests proving archive entries enqueue the correct pinned URL/checksum and raw-file entries enqueue each file.
- [x] Run full backend, desktop, Playwright, landing and Rust suites.
- [x] Validate one new real Phonon profile end to end in `.venv-phonon`: download, unpack, load with `fermion.load_speech`, transcribe the existing fixture and compare text closely enough to confirm the catalog layout works. Remove the temporary download after validation.
- [x] Commit: `test(models): cover expanded catalog and custom imports`.

### Task 5: Release 1.7.0

**Files:** version files, `CHANGELOG.md`, README, landing metadata and generated `landing-page/dist/**`.

- [x] Bump version to 1.7.0 and document added models, logos and import compatibility.
- [x] Build and install the 1.7.0 app, verify `/api/models` lists all 14 transcription models with metadata and logos render in the installed UI.
- [ ] Refresh Graphify, push a feature branch, open a PR, pass CI, merge with a merge commit, delete the branch, tag `v1.7.0`, and verify release and Pages deployment.
