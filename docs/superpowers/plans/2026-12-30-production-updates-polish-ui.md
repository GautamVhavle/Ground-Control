# Ground Control Production Updates, Polish, and UI Consistency Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a production-grade macOS update flow that checks GitHub Releases, downloads and verifies updates in the background, preserves every user setting and model, and restarts into the new version with one click, while fixing Translation, standardizing page frames, organizing Settings, adding an honest Apple Foundation Models option, and rebuilding the README as a showcase.

**Architecture:** The Tauri shell owns update discovery, signature verification, staged archive storage, pre-update backup, sidecar shutdown, atomic bundle replacement, and relaunch. React owns a small synchronized update state machine and surfaces one shared update surface in the Settings page and application shell. The Python backend remains the source of truth for persisted settings, model registration, caches, and Apple runtime capability. All tabs use one page-shell contract so page width, spacing, loading, and failure behavior are predictable.

**Tech Stack:** Tauri 2, Rust, React 19, TypeScript, Zustand, TanStack Query, Vitest, Playwright, Python 3.12, FastAPI, Pyright, Swift 6 FoundationModels on macOS 26, GitHub Actions, Tauri updater minisign, Tauri bundler.

**Spec:** This plan implements the user request of 2026-12-30 in the Ground Control repository. Product constraints from the repository and prior work are authoritative: macOS first, local-first privacy, no em dashes in project-owned text, no destructive writes to user data, no speaker playback during automated testing, and no claim of measured results without a benchmark.

## Global Constraints

- Keep the existing Tauri, React, Rust, Python, Phonon 2, and MLX stack. Do not replace the architecture.
- Do not commit updater private keys, passwords, model weights, screenshots containing personal data, or generated build directories.
- Do not delete or rewrite `~/Library/Application Support/Ground Control`, `~/Library/Caches/Ground Control/models`, user settings, transcript history, imported model manifests, or permissions.
- Update installation replaces only `/Applications/Ground Control.app` or the currently running app bundle. Data remains in the existing product data directories.
- Release artifacts are installed only after minisign verification, digest verification, compatibility checks, and a pre-update backup.
- Background checks must be quiet on network failure. Manual checks must show the real error and must never say "up to date" after a failed check.
- Automatic downloads default on. Installation and restart require one explicit user action on macOS.
- New versions must be strictly greater than the running version. Downgrades and unsigned-version manifests are rejected.
- All updater text, documentation, UI, and generated project-owned files contain no em dashes.
- Every automated end-to-end run uses isolated data directories and simulation mode. Never send audio to speakers.
- Keep phase commits small, reviewable, and independently testable. Commit each completed phase on `feat/production-updates-polish-ui`.

## Review Focus

- A user updates while the backend or Phonon worker is running: the archive must be staged first, the sidecar must stop before bundle replacement, and the relaunched app must use the same database.
- A download is interrupted, returns HTML or a partial archive, has a bad signature, or its version does not match the manifest: staging must fail with a safe message and leave the current app and data untouched.
- Settings, history, imported models, custom transformations, hotkeys, provider keys, or a downloaded model cache exist before an update: all must survive and remain readable after the new app first starts and migrations run.
- The update feed is offline, rate-limited, malformed, or unavailable on first launch: startup must finish quickly and quietly, and a manual retry must expose a clear recoverable state.
- Translation opens from the sidebar, after a lazy-chunk failure, while the backend reconnects, or with no LLM configured: it must always render inside the same content frame with a useful loading, error, or setup state.
- Apple Intelligence is unavailable, disabled by region, still downloading its model, or the Mac is below macOS 26: Settings must show why, keep Qwen available, and never route polish to an unavailable runtime.
- An update is available while a draft, recording, or active download exists: staging may continue in the background, but installation waits until the current recording or model download is safe to interrupt.

---

## Phase 1: Baseline, instrumentation, and isolated update harness

**Files:**
- Create: `apps/desktop/src-tauri/src/updater/staging.rs`
- Create: `apps/desktop/src-tauri/src/updater/backup.rs`
- Create: `apps/desktop/src-tauri/src/updater/policy.rs`
- Modify: `apps/desktop/src-tauri/src/updater.rs`
- Create: `scripts/macos/test-update-e2e.sh`
- Modify: `apps/desktop/src-tauri/Cargo.toml`
- Test: `apps/desktop/src-tauri/src/updater/tests.rs`

**Interfaces:**
- `pub fn compare_versions(current: &str, candidate: &str) -> Result<Ordering, UpdateError>` compares semantic versions and rejects non-increasing candidates.
- `pub fn stage_archive(root: &Path, bytes: &[u8], expected_sha256: &str) -> Result<StagedArchive, StageError>` writes atomically, restricts permissions, and verifies the digest.
- `pub fn backup_before_update(roots: &DataRoots, label: &str) -> Result<BackupReceipt, BackupError>` copies the database and imported-model manifest after the sidecar stops.
- `pub fn test_roots(base: &Path) -> DataRoots` gives every test a disposable database, cache, and backup directory.

- [ ] **Step 1:** Add pure Rust tests for version ordering, digests, partial files, unsafe paths, and backup retention before adding implementation.
- [ ] **Step 2:** Split updater logic into policy, staging, backup, and command modules so existing URL and error tests remain stable.
- [ ] **Step 3:** Implement atomic stage writes with mode `0600`, SHA-256 verification, bounded archive names, and cleanup of abandoned staging files.
- [ ] **Step 4:** Add an `update-e2e` driver that accepts a local manifest and test public key only when the build feature and isolated data overrides are both present.
- [ ] **Step 5:** Add the macOS isolated script. It creates a temporary data root, serves a fixture manifest, validates failure cases, and never targets `/Applications`.
- [ ] **Step 6:** Run `cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml` and the isolated harness. Commit as `test(updater): establish isolated update safety harness`.

## Phase 2: Staged download, verified install, backup, and relaunch

**Files:**
- Modify: `apps/desktop/src-tauri/src/updater.rs`
- Modify: `apps/desktop/src-tauri/src/updater/staging.rs`
- Modify: `apps/desktop/src-tauri/src/updater/backup.rs`
- Modify: `apps/desktop/src-tauri/src/lib.rs`
- Modify: `apps/desktop/src/services/updater.ts`
- Modify: `apps/desktop/src/stores/updates.ts`
- Test: `apps/desktop/src/test/services/updater.test.ts`
- Test: `apps/desktop/src/test/stores/updates.test.ts`

**Interfaces:**
- `download_update` downloads the pending update, verifies the plugin signature through `Update::download`, stages the bytes, emits `update://progress`, and returns a `PreparedUpdateInfo` with version and size.
- `install_update` rehashes the staged file, creates the pre-update backup, stops the sidecar tree, installs the verified bytes, and calls `app.restart()` on macOS.
- `discard_update` deletes the staged archive and pending update.
- `UpdaterService.downloadUpdate(): Promise<UpdateInfo>` and `UpdaterService.installUpdate(): Promise<void>` are separate operations.
- The Zustand state machine includes `idle`, `checking`, `available`, `downloading`, `ready`, `installing`, `restarting`, and `error`, with `progress`, `info`, `errorMessage`, `failedAction`, and `lastCheckedAt`.

- [ ] **Step 1:** Write failing Rust tests proving partial downloads are never installable, the digest is rechecked at install time, backup runs before replacement, and the sidecar is stopped before install.
- [ ] **Step 2:** Write Vitest tests for every state transition, duplicate clicks, progress after cancellation, manual check failure, automatic check failure, download failure, and install failure.
- [ ] **Step 3:** Implement staged download and install commands. On macOS, use `SidecarSlot::terminate_current`, verify the staged digest, install, and `app.restart()` only after `install` succeeds.
- [ ] **Step 4:** Implement cleanup for stale staged archives and keep only the three newest pre-update backups.
- [ ] **Step 5:** Update the TypeScript service wrapper and Zustand store to expose separate download and install actions with race protection.
- [ ] **Step 6:** Run Rust tests, desktop Vitest, typecheck, and the isolated macOS harness. Commit as `feat(updater): stage, verify, back up, and relaunch safely`.

## Phase 3: Background checks and one-click update surface

**Files:**
- Create: `apps/desktop/src/hooks/useBackgroundUpdates.ts`
- Create: `apps/desktop/src/components/updates/UpdateBanner.tsx`
- Create: `apps/desktop/src/components/updates/UpdateCard.tsx`
- Modify: `apps/desktop/src/app.tsx`
- Modify: `apps/desktop/src/pages/Settings.tsx`
- Modify: `apps/desktop/src/stores/updates.ts`
- Test: `apps/desktop/src/test/hooks/useBackgroundUpdates.test.tsx`
- Test: `apps/desktop/src/test/components/UpdateBanner.test.tsx`

**Interfaces:**
- `useBackgroundUpdates(service)` checks after a short startup delay, repeats every six hours while the window is alive, and respects `settings.updates.auto_check`.
- A successful available check automatically starts `downloadUpdate` when `auto_download` is enabled.
- `UpdateBanner` appears outside the page scroll area and shows `Downloading 42%`, `Ready to restart`, `Installing`, or a quiet retry state. It never shifts the window layout.
- `UpdateCard` in Settings owns manual check, release notes, last checked time, automatic-check preference, retry, and Restart to update.

- [ ] **Step 1:** Write component and hook tests with fake timers and an injected service before integrating.
- [ ] **Step 2:** Implement startup delay, six-hour interval, manual check, automatic download, dismissal per version, and persistence of `dismissed_version` through the existing settings API.
- [ ] **Step 3:** Replace the browser-only Updates row with the production UpdateCard and add the shell-level UpdateBanner.
- [ ] **Step 4:** Add accessible labels, keyboard focus behavior, and reduced-motion-safe progress presentation.
- [ ] **Step 5:** Verify the banner does not change the content frame dimensions at any state.
- [ ] **Step 6:** Run desktop tests and lint. Commit as `feat(updates): add background checks and one-click restart UI`.

## Phase 4: macOS release signing and updater manifest pipeline

**Files:**
- Create: `.github/workflows/release.yml`
- Create: `scripts/macos/release-update.sh`
- Create: `scripts/macos/build-update-manifest.py`
- Modify: `scripts/macos/build-app.sh`
- Modify: `apps/desktop/src-tauri/tauri.conf.json`
- Modify: `docs/DISTRIBUTION.md`
- Modify: `docs/CODE_SIGNING.md`
- Test: `backend/tests/unit/test_update_manifest.py`

**Interfaces:**
- `scripts/macos/build-update-manifest.py --version V --archive A --signature S --notes-file N --output latest.json` writes the Tauri schema with `darwin-aarch64`.
- The release workflow builds the app, signs the `.app.tar.gz`, computes SHA-256, writes `latest.json`, verifies it, and uploads the DMG, archive, signature, and manifest.
- `requireSignedVersion` is enabled in the updater plugin config for production.
- Release jobs fail when required signing secrets are absent. They never generate a production key inside CI.

- [ ] **Step 1:** Add Python manifest tests for valid input, missing signature, wrong version, URL traversal, and deterministic output.
- [ ] **Step 2:** Implement manifest generation and validation using the Tauri updater schema.
- [ ] **Step 3:** Replace `createUpdaterArtifacts: false` workaround with explicit post-sign archive creation so the final relocated `.app` is the signed archive.
- [ ] **Step 4:** Add the macOS GitHub Actions release workflow with pinned action versions and least-privilege permissions.
- [ ] **Step 5:** Document generation, storage, rotation, and the one-time manual upgrade from v1.2, whose build never used the in-app updater UI.
- [ ] **Step 6:** Validate the workflow with `actionlint` if available, run the manifest tests, and do a local unsigned dry run that stops before publishing. Commit as `ci(release): publish signed macOS updater artifacts`.

## Phase 5: Production update data safety and migration regression coverage

**Files:**
- Create: `backend/tests/integration/test_update_persistence.py`
- Create: `backend/groundcontrol/data/_snapshot.py`
- Modify: `backend/groundcontrol/api/app.py`
- Modify: `backend/groundcontrol/database/_migrations.py`
- Modify: `apps/desktop/src-tauri/src/updater/backup.rs`
- Test: `backend/tests/unit/test_data_snapshot.py`

**Interfaces:**
- `create_data_snapshot(db_path, model_root, destination)` uses SQLite's online backup API and copies the imported-model manifest plus config metadata, never model weights.
- `restore_data_snapshot(snapshot, db_path, model_root)` is an isolated maintenance command only and never runs automatically during an update.
- The application records `update.previous_version` and `update.installed_at` after the first successful launch of the new version.

- [ ] **Step 1:** Create an isolated database with settings, custom modes, transcript history, and an imported-model manifest entry. Record deterministic hashes and selected values.
- [ ] **Step 2:** Add tests for snapshot creation, snapshot restore, schema migration after snapshot, and preservation of invalid-but-tolerated legacy update settings.
- [ ] **Step 3:** Implement SQLite online backup and manifest copy with permissions and retention limits.
- [ ] **Step 4:** Add an integration test that simulates launching a newer backend against the preserved database and verifies every value remains intact.
- [ ] **Step 5:** Add startup telemetry from the updater that records the completed transition without exposing personal data.
- [ ] **Step 6:** Run focused backend tests and the isolated update harness. Commit as `test(updates): protect and verify user data across upgrades`.

## Phase 6: Shared page shell, Translation repair, and Settings organization

**Files:**
- Create: `apps/desktop/src/components/layout/PageShell.tsx`
- Create: `apps/desktop/src/components/layout/PageHeader.tsx`
- Modify: `apps/desktop/src/components/layout/Layout.tsx`
- Modify: `apps/desktop/src/components/layout/PageErrorBoundary.tsx`
- Modify: `apps/desktop/src/components/layout/PageSkeleton.tsx`
- Modify: `apps/desktop/src/pages/Translation.tsx`
- Modify: `apps/desktop/src/pages/Settings.tsx`
- Modify: `apps/desktop/src/pages/Dashboard.tsx`
- Modify: `apps/desktop/src/pages/LLMs.tsx`
- Modify: `apps/desktop/src/pages/SpeechModels.tsx`
- Modify: `apps/desktop/src/pages/Modes.tsx`
- Modify: `apps/desktop/src/pages/VoiceAgent.tsx`
- Modify: `apps/desktop/src/pages/AskAI.tsx`
- Modify: `apps/desktop/src/pages/Audio.tsx`
- Modify: `apps/desktop/src/pages/History.tsx`
- Modify: `apps/desktop/src/pages/About.tsx`
- Modify: `apps/desktop/src/pages/Developer.tsx`
- Modify: `apps/desktop/src/pages/Productivity.tsx`
- Modify: `apps/desktop/src/styles/globals.css`
- Test: `apps/desktop/src/test/components/PageShell.test.tsx`
- Test: `apps/desktop/src/test/pages/Translation.test.tsx`
- Test: `apps/desktop/src/test/pages/Settings.test.tsx`

**Interfaces:**
- `PageShell({ children, width?: "standard" | "wide" | "history", className? })` owns the common max width, horizontal inset, vertical rhythm, and bottom padding.
- `PageHeader({ eyebrow?, title, description?, actions?, status? })` owns the common title typography and action alignment.
- Standard width is `900px`. History may use `980px`. The outer Layout supplies one consistent scroll container and never adds page-specific frame margins.
- Translation fetches settings with an error state, tolerates missing optional fields, and renders a `PageShell` in loading, missing-LLM, disconnected, and ready states.

- [ ] **Step 1:** Add tests for PageShell width classes, PageHeader landmarks, Translation loading/error/retry, and Settings section labels and update controls.
- [ ] **Step 2:** Reproduce and isolate the Translation failure under the lazy route, including an intentionally rejected dynamic import.
- [ ] **Step 3:** Implement the shared shell and migrate every standard page to it, preserving History's required taller layout.
- [ ] **Step 4:** Reorganize Settings into four scannable groups: General, Capture, AI, and Advanced. Move Updates into a clearly labeled Software update group with version, check, automatic checks, release notes, progress, and restart.
- [ ] **Step 5:** Replace inconsistent color utilities on Translation and Settings with semantic theme tokens that work in light and dark themes.
- [ ] **Step 6:** Run desktop tests, typecheck, lint, and visually inspect all pages in the built app. Commit as `fix(ui): unify page frames and repair Translation and Settings`.

## Phase 7: Apple Foundation Models eligibility and optional local polish

**Files:**
- Create: `apps/desktop/native/apple-polish/Sources/GroundControlApplePolish/main.swift`
- Create: `apps/desktop/native/apple-polish/Package.swift`
- Create: `scripts/macos/build-apple-polish.sh`
- Create: `backend/groundcontrol/corrections/_apple.py`
- Modify: `backend/groundcontrol/corrections/_service.py`
- Modify: `backend/groundcontrol/config/settings.py`
- Modify: `backend/groundcontrol/api/routes/corrections.py`
- Modify: `backend/groundcontrol/models/_catalog.py`
- Modify: `apps/desktop/src/pages/SpeechModels.tsx`
- Modify: `apps/desktop/src/pages/Modes.tsx`
- Modify: `apps/desktop/src/components/settings/MacPermissionsCard.tsx`
- Modify: `scripts/macos/build-workers.sh`
- Modify: `apps/desktop/src-tauri/tauri.macos.conf.json`
- Test: `backend/tests/unit/test_apple_polish.py`
- Test: `apps/desktop/src/test/pages/SpeechModels.test.tsx`

**Interfaces:**
- `GET /api/corrections/apple/status` returns `{ platform_supported, os_supported, framework_available, model_available, reason, recommended_fallback }`.
- `AppleFoundationCorrectionService` launches the bundled Swift helper for status and single-shot rewrites. It never launches on unsupported macOS versions.
- `CorrectionSettings.provider` accepts `auto`, `mlx`, `gguf`, or `apple`, with Apple only selected after an explicit user opt-in.
- The models page shows Apple Foundation Models as eligible or explains the exact unmet requirement and keeps Qwen selectable.

- [ ] **Step 1:** Probe `SystemLanguageModel.default.availability` in a small Swift executable compiled with the macOS 26 SDK and a deployment target of macOS 12 using availability guards.
- [ ] **Step 2:** Write backend tests around subprocess timeouts, malformed JSON, unsupported environments, fallback selection, and never routing automatically when Apple is unavailable.
- [ ] **Step 3:** Implement the Swift helper with stdin/stdout JSON, a hard timeout in Python, no network use, and no audio access.
- [ ] **Step 4:** Integrate the service into `CorrectionRuntime` and expose the eligibility endpoint and UI state.
- [ ] **Step 5:** Build and bundle the helper only on macOS. If compilation fails on the current SDK, ship the honest status path and document the blocker instead of faking support.
- [ ] **Step 6:** Run backend and desktop tests. Commit as `feat(corrections): add Apple Foundation Models eligibility and optional polish`.

## Phase 8: Measured Apple polish versus Qwen report

**Files:**
- Create: `scripts/benchmark-corrections.py`
- Create: `docs/reports/apple-foundation-models-vs-qwen.md`
- Create: `docs/reports/fixtures/polish-cases.json`
- Test: `backend/tests/unit/test_benchmark_script.py`

**Interfaces:**
- The benchmark runs the same fixed transcript cases against Apple Foundation Models and Qwen2.5 0.5B MLX, with a warmup pass, at least five timed iterations, output fidelity checks, and p50/p95 latency.
- The report distinguishes measured local results from expected behavior and lists the machine, macOS version, model revision, prompt version, and exact command.

- [ ] **Step 1:** Define short, medium, fillers-heavy, punctuation-heavy, and tone-rewrite cases with accepted output assertions.
- [ ] **Step 2:** Implement the benchmark runner with deterministic case ordering and no network models.
- [ ] **Step 3:** Run Qwen on this Mac and record actual latency. Run Apple only if the native model is available.
- [ ] **Step 4:** Write the report with a clear verdict: quality, latency, memory cost, offline availability, and when each model should be the default.
- [ ] **Step 5:** Do not include invented numbers for Apple when the model is unavailable. State the limitation and the exact command to obtain the result later.
- [ ] **Step 6:** Commit as `docs(polish): benchmark Apple Foundation Models and Qwen`.

## Phase 9: Motion, accessibility, and state polish

**Files:**
- Modify: `apps/desktop/src/components/updates/UpdateBanner.tsx`
- Modify: `apps/desktop/src/components/updates/UpdateCard.tsx`
- Modify: `apps/desktop/src/pages/Translation.tsx`
- Modify: `apps/desktop/src/pages/Settings.tsx`
- Modify: `apps/desktop/src/styles/globals.css`
- Modify: `apps/desktop/src/components/SplashScreen.tsx` if present
- Test: `apps/desktop/src/test/pages/Translation.test.tsx`
- Test: `apps/desktop/src/test/pages/Settings.test.tsx`
- Test: `apps/desktop/src/test/components/UpdateBanner.test.tsx`

**Interfaces:**
- Update transitions use only transform and opacity, honor `prefers-reduced-motion`, and do not repaint the whole window.
- Every async page has loading, empty, error, and retry states inside the shared shell.
- Splash and onboarding remain compatible with the first launch after an update and never reset user choices.

- [ ] **Step 1:** Add component tests for reduced motion, keyboard operation, focus retention after retries, and screen-reader status text.
- [ ] **Step 2:** Add subtle update state transitions without a looping idle animation or layout shift.
- [ ] **Step 3:** Standardize spinners, skeleton height, empty states, and error copy across translated and migrated pages.
- [ ] **Step 4:** Check both dark and light semantic colors, including contrast on translucent surfaces.
- [ ] **Step 5:** Run ESLint, typecheck, Vitest, and a visual pass in the built Tauri app. Commit as `polish(ui): finish motion, accessibility, and state consistency`.

## Phase 10: Verification, README showcase, PR, merge, and branch cleanup

**Files:**
- Modify: `README.md`
- Modify: `docs/DISTRIBUTION.md`
- Modify: `CHANGELOG.md`
- Modify: `apps/desktop/src-tauri/tauri.conf.json`
- Modify: `apps/desktop/src-tauri/Cargo.toml`
- Modify: `apps/desktop/package.json`
- Modify: `landing-page/package.json`
- Modify: `pyproject.toml`
- Test: `scripts/macos/test-update-e2e.sh`

**Interfaces:**
- Version 1.3.0 is the first updater-capable release. Release notes explain the one-time manual update from 1.2 and the ongoing in-app flow from 1.3 onward.
- The README hero uses the real Ground Control identity, a concise product promise, macOS download CTA, version status, a readable feature overview, update-flow explanation, model and provider coverage, architecture, privacy, development, and MIT footer.

- [ ] **Step 1:** Run focused checks: backend unit tests, desktop Vitest, typecheck, lint, Rust tests, manifest tests, and translation and Settings tests.
- [ ] **Step 2:** Run the full isolated E2E suite with `GROUNDCONTROL_ENABLE_SIMULATION=1` and disposable update data. Test update available, auto-download, restart ready, install failure, translation open, Settings tabs, and model eligibility display.
- [ ] **Step 3:** Build the macOS app and DMG only after all tests pass. Verify code signatures, archive signature, manifest signature/version, update digest, and bundle contents.
- [ ] **Step 4:** Rewrite the README and update the changelog, distribution guide, and version metadata. Verify no em dashes and no stale BLIMITLESS or browser-only update claims remain.
- [ ] **Step 5:** Run `graphify update . --force`, review the diff for secrets, binary bloat, generated files, and `.gitignore` coverage, then commit as `docs: prepare Ground Control 1.3 release`.
- [ ] **Step 6:** Push the feature branch, open a PR with the plan, verification results, update-safety evidence, and known signing/Apple runtime limitations, wait for checks, merge into `main`, delete the remote and local feature branch, and verify `main` is clean and current.

---

## Plan Self-Review

**Coverage review:** All requested areas map to a phase: VS Code-style background updates and restart, data preservation, Settings organization, Translation repair, consistent content frames, Apple Foundation Models eligibility and optional polish, a measured Qwen comparison, README showcase, phase commits, a feature branch, a PR, merge, and deletion.

**Gap review and corrections applied:**

1. The first draft treated `download_and_install` as one operation. The plan now separates staging from install so automatic download is real and macOS can wait for the user's Restart click.
2. The first draft only called the updater's existing exit hook. The plan now stops the sidecar explicitly on macOS, where the library does not invoke that hook, before replacing the bundle.
3. The first draft assumed a saved signing key existed. The audit confirmed no local key or GitHub secret exists. Phase 4 therefore documents and supplies the missing signing inputs, enables signed-version checks, and treats v1.2 as requiring one manual upgrade because its UI never used the updater.
4. The first draft did not protect a staged archive from tampering between download and install. Phase 1 and Phase 2 now store the verified digest, restrict permissions, and rehash immediately before replacement.
5. The first draft would have reported Apple Foundation Models support from OS version alone. Phase 7 now checks actual framework and `SystemLanguageModel` availability and keeps Qwen available on every unsupported path.
6. The first draft had no reproducible way to compare Apple and Qwen. Phase 8 now requires fixed fixtures, warmups, repeated timings, a named machine, and honest missing-data handling.
7. The first draft could have tested against the real profile by accident. Every updater phase now requires isolated roots and explicitly avoids speaker playback.

No unresolved spec gaps remain for implementation. Production release publication still depends on private signing credentials being stored in GitHub Actions secrets. The code and workflow will fail safely until those credentials are configured.
