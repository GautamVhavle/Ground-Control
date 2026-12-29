# Production Readiness Review

**Date**: 2026-07-02
**Reviewer Role**: Principal Software Architect
**Scope**: Architecture, roadmap, packaging, distribution, and task completeness for commercial Windows desktop release
**Status**: In-progress implementation (core application and endpoints implemented)

---

## 1. Strengths

### Architecture

- **Clean two-process separation**: GUI and backend are fully independent. Closing the window does not kill the backend service - a critical UX requirement for a background transcription tool.
- **Protocol-based dependency inversion**: Python `Protocol` classes for `SpeechEngine`, `LLMProvider`, and other interfaces enable provider swapping without code changes. This is well-suited for a product that will add engines over time.
- **LLM as optional layer**: The hard constraint that the app works perfectly without any LLM is architecturally enforced - the pipeline skips the LLM step entirely when disabled. This avoids a class of bugs where optional features become silently required.
- **WebSocket + REST split**: Real-time events (recording, progress) over WebSocket, CRUD over REST. This is the correct split for this workload.

### Distribution

- **Comprehensive installer strategy**: NSIS (consumer) + MSI (enterprise/GPO) + portable zip covers all deployment scenarios.
- **AppData conventions are correct**: Roaming for config/DB (syncs across machines), Local for models/logs/cache (machine-specific). This follows Windows best practices.
- **Models excluded from installer**: Keeping 75MB–4GB models out of the installer is essential. The post-install download flow is the right approach.

### Developer Experience

- **Monorepo with clear boundaries**: Frontend, backend, Tauri, and scripts are well-separated with independent toolchains.
- **Comprehensive CI**: Lint, typecheck, format check, and test for both frontend and backend, with a gated Tauri build step.
- **CLAUDE.md distribution constraints**: The 8 rules in CLAUDE.md create a strong guard against common packaging mistakes during implementation.

### Roadmap

- **10-phase task structure**: Tasks are well-scoped, dependencies are explicit, and acceptance criteria are measurable.
- **Phase 10 (Distribution)** is thorough: PyInstaller spec, AppData management, build scripts, CI/CD, distribution testing, startup integration, auto-update, and code signing are all tracked.

---

## 2. Weaknesses

### W1: `bootstrap.py` hardcodes log path

**File**: `backend/groundcontrol/startup/bootstrap.py`
**Issue**: `logger.add("logs/groundcontrol_{time:YYYY-MM-DD}.log", ...)` writes to a relative path. In production (installed to Program Files), this either fails silently or writes to an unpredictable location. Violates CLAUDE.md distribution constraint #1 ("No hardcoded paths").
**Impact**: High. This will cause data loss (missing logs) or crashes on first production build.
**Fix**: Must use the path resolver (Task 10.2) to resolve `%LOCALAPPDATA%\Ground Control\logs\`.

### W2: No database migration framework is specified

**File**: `docs/DATABASE.md`
**Issue**: Migrations are described as "numbered Python modules" but there is no migration framework (Alembic, custom runner, etc.) and no schema versioning strategy beyond "a `_migrations` table." For a commercial app that will ship updates for years, this is insufficient.
**Impact**: Medium-high. Schema changes in updates will either fail or corrupt user databases.
**Recommendation**: Task 7.1 acceptance criteria should specify: migration runner with forward-only migrations, transaction-wrapped DDL, dry-run validation, and backup before migration.

### W3: No configuration migration strategy

**Issue**: Settings are stored as key-value pairs in SQLite. When settings keys are renamed, removed, or restructured across versions, there is no documented migration path.
**Impact**: Medium. Users upgrading from v1.0 to v2.0 could lose settings or encounter validation errors on startup.
**Recommendation**: Add a settings migration step that runs alongside database migrations. Version the settings schema independently.

### W4: No error recovery UX

**Issue**: The architecture describes crash restart (3 retries), but there is no user-facing error state. What does the user see when the backend fails to start after 3 retries? What about model load failures, disk full during download, or corrupted database?
**Impact**: Medium. Users will see a blank or stuck UI with no indication of what went wrong.
**Recommendation**: Add a frontend error boundary with specific error states: backend unreachable, model load failed, disk full, database corrupted. Each should have a user action (retry, free disk space, reset database).

### W5: No cancellation mechanism for long-running AI operations

**Issue**: STT and LLM inference can take seconds. There is no documented way for the user to cancel a transcription in progress. The WebSocket events include `transcription.started` but no `transcription.cancelled`.
**Impact**: Low-medium. Users may be stuck waiting for slow operations with no recourse.
**Recommendation**: Add cancellation support to the speech and LLM pipeline protocols. Add `transcription.cancelled` WebSocket event.

### W6: Stress test targets may be unrealistic without implementation guidance

**Issue**: TESTING.md specifies "8 hours continuous transcription" and "10,000+ history entries" but there is no task or acceptance criterion for memory leak detection, resource cleanup, or long-running stability. Stress tests are meaningless without monitoring.
**Impact**: Low. This is a testing gap that will be caught during implementation.

---

## 3. Risks

### R1: PyInstaller binary size - CUDA DLL bloat (HIGH)

**Risk**: The size budget estimates 200–400 MB for CUDA runtime DLLs. In practice, bundling `ctranslate2` + `torch` (if faster-whisper pulls it in) + CUDA toolkit DLLs can easily exceed 1 GB. This makes the installer impractical for many users.
**Mitigation**: (a) Build two variants - CPU-only (~80 MB) and GPU (~500 MB). (b) Audit faster-whisper's transitive dependencies; consider stripping unused CUDA architectures. (c) Add installer size as a CI gate.

### R2: Windows Defender / SmartScreen false positives (HIGH)

**Risk**: Unsigned PyInstaller executables are frequently flagged by Windows Defender as malware. SmartScreen will block the installer for all users until the binary accumulates enough reputation. This is documented in Task 10.9 (code signing) as "future," but it is a **launch blocker** for any public release.
**Mitigation**: (a) Move code signing from "future" to "required for first public release." (b) Budget for an EV code signing certificate (~$300–500/year). (c) Submit to Microsoft for SmartScreen reputation analysis.

### R3: PyInstaller + faster-whisper compatibility (MEDIUM)

**Risk**: `faster-whisper` uses `ctranslate2`, which has complex native library dependencies (CUDA, cuBLAS, cuDNN). PyInstaller's hidden import detection often misses these. This is the most common failure mode in PyInstaller-based AI apps.
**Mitigation**: (a) Task 10.1 smoke test must run on a clean Windows VM with no dev tools. (b) Create a CI job that tests the sidecar binary in an isolated environment. (c) Document every hidden import explicitly in the .spec file.

### R4: Port conflict on multi-instance (MEDIUM)

**Risk**: The backend scans upward from port 8741 on conflict, but there is no single-instance enforcement. Two Ground Control instances could start, each claiming a different port. The frontend (hardcoded to connect to port 8741) would connect to the wrong one.
**Mitigation**: Add single-instance enforcement via a named mutex (Windows) or lock file. This is a missing task (see Section 7).

### R5: GPU driver version incompatibility (MEDIUM)

**Risk**: Bundling CUDA runtime DLLs without verifying the user's GPU driver version can cause silent failures or crashes. CUDA 12.x requires driver ≥ 525.x. Users with older drivers will see opaque errors.
**Mitigation**: Add GPU detection at startup: enumerate CUDA devices, check driver version, and report capabilities to the frontend. Degrade gracefully to CPU if GPU is unavailable or incompatible.

### R6: No telemetry means no crash visibility (LOW)

**Risk**: Privacy-first policy means no crash reporting. When users encounter bugs, there is no automatic way to collect diagnostics.
**Mitigation**: Build a local crash dump system: catch unhandled exceptions, write structured crash reports to `%LOCALAPPDATA%\Ground Control\logs\crashes\`, and provide a "Report Issue" button that bundles crash logs for manual submission.

---

## 4. Missing Production Features

These capabilities are not covered by any existing task and are necessary for a commercial release:

| #   | Feature                                          | Priority | Rationale                                                                                      |
| --- | ------------------------------------------------ | -------- | ---------------------------------------------------------------------------------------------- |
| M1  | Single-instance enforcement                      | High     | Prevents port conflicts, duplicate tray icons, and database locking issues                     |
| M2  | GPU/CUDA detection and graceful fallback         | High     | Users without compatible GPUs need CPU-only mode without manual configuration                  |
| M3  | First-run experience / onboarding wizard         | Medium   | Users need guidance on: download a speech model, configure microphone, test transcription      |
| M4  | Disk space checks before model download          | Medium   | Models are 75MB–4GB; downloading without space check leads to partial files and corruption     |
| M5  | Local crash dump system                          | Medium   | Without telemetry, structured crash reports are the only diagnostic path                       |
| M6  | Visual C++ runtime dependency handling           | Medium   | PyInstaller binaries may require VC++ redistributable; installer should bundle or check for it |
| M7  | Cancellation of in-progress AI operations        | Medium   | Users need to abort slow transcriptions or LLM operations                                      |
| M8  | Configuration/settings migration across versions | Medium   | Prevents settings loss or validation errors during upgrades                                    |
| M9  | Network proxy support for model downloads        | Low      | Enterprise users behind proxies cannot download models without proxy configuration             |
| M10 | Graceful degradation when disk is full           | Low      | Write operations (database, logs, downloads) must handle disk-full errors without crashing     |
| M11 | Database backup before migration                 | Low      | Safety net for schema changes in updates                                                       |
| M12 | Semantic versioning enforcement                  | Low      | Changelog, version bumps, and compatibility tracking                                           |

---

## 5. Packaging Review

### PyInstaller Sidecar (Task 10.1)

| Criterion                  | Status     | Notes                                                                          |
| -------------------------- | ---------- | ------------------------------------------------------------------------------ |
| .spec file exists          | Not yet    | Expected - this is pre-implementation                                          |
| Entry point defined        | Documented | `groundcontrol/__main__.py`                                                       |
| Hidden imports enumerated  | Documented | Task mentions it, but the actual list must be discovered during implementation |
| CUDA DLLs bundled          | Documented | Size risk (R1) applies                                                         |
| Silero VAD model bundled   | Documented | Correct - VAD model is small (~2 MB)                                           |
| Test dependencies excluded | Documented | Must also exclude: `pytest`, `ruff`, `pyright`, `httpx`                        |
| Sidecar naming convention  | Correct    | `ground-control-backend-x86_64-pc-windows-msvc.exe`                                |
| Build script exists        | Not yet    | `scripts/build-sidecar.ps1` - task 10.4                                        |
| Smoke test defined         | Yes        | Health endpoint check on clean machine                                         |

**Assessment**: The packaging design is sound. The primary risks are CUDA DLL bloat (R1) and hidden import failures (R3). Both are addressable during implementation but require dedicated CI validation.

### Tauri Bundle (tauri.conf.json)

| Criterion      | Status     | Notes                                                                                      |
| -------------- | ---------- | ------------------------------------------------------------------------------------------ |
| Bundle targets | Correct    | `["nsis", "msi"]`                                                                          |
| Sidecar path   | Correct    | `"binaries/ground-control-backend"`                                                            |
| NSIS config    | Correct    | `installMode: "both"`, desktop + startMenu shortcuts                                       |
| Resources      | Correct    | `"binaries/ground-control-backend-*": "./"`                                                    |
| Icons          | Incomplete | References icons not yet created (`32x32.png`, `128x128.png`, `icon.ico`)                  |
| MSI config     | Minimal    | Tauri generates MSI from WiX; no custom WiX configuration - acceptable for initial release |

**Assessment**: Configuration is correct for the build pipeline. Missing icons must be created before the first build.

---

## 6. Release Readiness Review

### CI/CD Pipeline (release.yml)

| Criterion        | Status          | Notes                                                                                      |
| ---------------- | --------------- | ------------------------------------------------------------------------------------------ |
| Trigger          | Correct         | `v*` tag push                                                                              |
| Lint + test gate | Correct         | Backend tests + frontend tests before build                                                |
| Sidecar build    | Correct         | `powershell -File scripts/build-sidecar.ps1`                                               |
| Tauri build      | Correct         | `pnpm tauri build`                                                                         |
| SHA256 checksums | Correct         | Generated for all artifacts > 1 MB                                                         |
| Artifact upload  | Correct         | NSIS .exe, MSI .msi, SHA256SUMS.txt                                                        |
| Draft release    | Correct         | Manual publish required - good safety net                                                  |
| Portable zip     | Missing         | Task 10.5 mentions portable zip, but `release.yml` does not build or upload it             |
| Release notes    | Partial         | `generate_release_notes: true` uses GitHub's auto-generated notes; no structured changelog |
| Code signing     | Not implemented | Expected - marked as future (Task 10.9)                                                    |

**Gaps**:

1. **Portable zip not in CI**: `build-portable.ps1` is not called in the release workflow. The portable zip must be added as a release artifact.
2. **No version validation**: The workflow does not verify that the git tag matches the version in `pyproject.toml`, `tauri.conf.json`, or `package.json`. Version mismatches will produce confusing releases.
3. **No artifact size gate**: Large CUDA builds could silently balloon. Add a step that fails if any artifact exceeds a size threshold.

### CI Pipeline (ci.yml)

| Criterion                 | Status  | Notes                                    |
| ------------------------- | ------- | ---------------------------------------- |
| PR gate                   | Correct | Runs on push to main and PR to main      |
| Concurrency               | Correct | Cancel in-progress for same ref          |
| Frontend lint + typecheck | Correct | ESLint, TypeScript, Prettier             |
| Backend lint + typecheck  | Correct | ruff, pyright                            |
| Frontend tests            | Correct | Vitest                                   |
| Backend tests             | Correct | pytest with coverage                     |
| Tauri build               | Correct | Windows runner, gated on all 4 test jobs |

**Assessment**: CI pipeline is well-structured. No gaps for initial development.

---

## 7. Distribution Readiness Review

### Windows Data Conventions

| Requirement                          | Status     | Notes                                      |
| ------------------------------------ | ---------- | ------------------------------------------ |
| `%LOCALAPPDATA%\Ground Control\models\`  | Documented | Task 10.2 covers this                      |
| `%LOCALAPPDATA%\Ground Control\logs\`    | Documented | But `bootstrap.py` currently violates this |
| `%LOCALAPPDATA%\Ground Control\cache\`   | Documented | Task 10.2 covers this                      |
| `%APPDATA%\Ground Control\config\`       | Documented | Task 10.2 covers this                      |
| `%APPDATA%\Ground Control\groundcontrol.db` | Documented | Task 10.2 covers this                      |
| Auto-create on first launch          | Documented | Task 10.2 acceptance criteria              |
| Install dir read-only at runtime     | Documented | CLAUDE.md constraint                       |

**Assessment**: Directory conventions are correctly designed. Implementation depends on Task 10.2 (path resolver).

### Installer Features

| Requirement                      | Status      | Notes                                                        |
| -------------------------------- | ----------- | ------------------------------------------------------------ |
| Start Menu shortcut              | Configured  | `tauri.conf.json`                                            |
| Desktop shortcut (optional)      | Configured  | `tauri.conf.json`                                            |
| Add/Remove Programs registration | Automatic   | Tauri bundler handles this                                   |
| Silent install (`/S`, `/qn`)     | Configured  | NSIS `installMode: "both"`                                   |
| Uninstall removes Program Files  | Automatic   | Tauri bundler handles this                                   |
| Uninstall preserves AppData      | Documented  | Must be implemented in NSIS custom script                    |
| Run after install                | Documented  | Not configured in tauri.conf.json - needs NSIS customization |
| VC++ redistributable check       | Not planned | Missing feature M6                                           |

### Post-Install Experience

| Requirement                   | Status          | Notes                                                   |
| ----------------------------- | --------------- | ------------------------------------------------------- |
| App launches successfully     | Depends on impl | Sidecar must start, health check must pass              |
| Onboarding wizard             | Not planned     | Missing feature M3                                      |
| First model download guidance | Not planned     | Missing feature M3                                      |
| Microphone permission prompt  | Not planned     | Windows may prompt; app should handle denial gracefully |

---

## 8. Updated Task List

The following changes are **additions or modifications** to existing tasks. The existing roadmap is not regenerated.

### New Tasks

#### Task 10.10: Single-Instance Enforcement

**Objective**: Prevent multiple Ground Control instances from running simultaneously.

**Dependencies**: Task 1.6 (Tauri sidecar integration)

**Acceptance Criteria**:

- Named mutex (`Global\Ground ControlMutex`) acquired on launch
- If mutex already held: bring existing window to foreground and exit
- Works for both installed and portable builds
- Sidecar process also checks for existing instance (lock file or port check)

**Required Tests**:

- Unit: mutex acquisition and release
- Integration: second launch attempt activates first instance

---

#### Task 10.11: GPU Detection and Fallback

**Objective**: Detect GPU capabilities at startup and configure the speech engine accordingly.

**Dependencies**: Task 4.1 (speech engine interface)

**Acceptance Criteria**:

- Enumerate CUDA-capable devices at startup
- Report: GPU name, VRAM, CUDA version, driver version
- If no compatible GPU: auto-select CPU execution mode
- If GPU driver too old: warn user, fall back to CPU
- GPU status reported in `/api/system/info` and displayed on Dashboard
- No crash or hang if CUDA DLLs are present but GPU is incompatible

**Required Tests**:

- Unit: GPU detection returns structured info (mocked)
- Unit: fallback to CPU when no GPU detected
- Unit: driver version check logic

---

#### Task 10.12: First-Run Onboarding

**Objective**: Guide new users through initial setup after first launch.

**Dependencies**: Task 8.1 (dashboard), Task 5.2 (download manager), Task 3.1 (microphone enumeration)

**Acceptance Criteria**:

- Detect first launch (no database exists or version flag)
- Guided steps: (1) select microphone, (2) download a speech model, (3) test transcription
- Skip button on each step
- "Don't show again" option
- Onboarding state persisted in settings

**Required Tests**:

- Unit: first-launch detection logic
- Unit: onboarding step progression
- Unit: skip and dismiss behavior

---

#### Task 10.13: Disk Space Validation

**Objective**: Check available disk space before model downloads and warn when disk is low.

**Dependencies**: Task 5.2 (download manager), Task 10.2 (path resolver)

**Acceptance Criteria**:

- Before starting download: check free space on target drive ≥ model size + 500 MB buffer
- If insufficient: show error with required vs available space
- Periodic check during download; pause if space drops below threshold
- Warn if `%LOCALAPPDATA%` drive has < 1 GB free on startup

**Required Tests**:

- Unit: space check returns correct result (mocked)
- Unit: download blocked when space insufficient
- Unit: warning triggered at threshold

---

#### Task 10.14: Local Crash Reporting

**Objective**: Capture unhandled exceptions and write structured crash reports for user-initiated bug reporting.

**Dependencies**: Task 1.5 (logging framework), Task 10.2 (path resolver)

**Acceptance Criteria**:

- Global exception handler catches all unhandled exceptions
- Crash report written to `%LOCALAPPDATA%\Ground Control\logs\crashes\crash_{timestamp}.json`
- Report includes: exception type, traceback, system info, app version, loaded models
- Keeps last 20 crash reports, auto-deletes older ones
- "Report Issue" button in About page bundles recent crash reports

**Required Tests**:

- Unit: crash report written on unhandled exception
- Unit: report contains required fields
- Unit: old reports auto-cleaned

---

### Modified Tasks

#### Task 10.5 (Release CI/CD Pipeline) - Additional Acceptance Criteria

Add to existing acceptance criteria:

- Portable zip built and uploaded as release artifact
- Version tag validated against `pyproject.toml` version, `tauri.conf.json` version, and root `package.json` version; build fails on mismatch
- Artifact size check: fail if any single artifact exceeds 600 MB (configurable threshold)

#### Task 7.1 (SQLite Schema and Migrations) - Additional Acceptance Criteria

Add to existing acceptance criteria:

- Migration runner executes forward-only numbered migrations
- Each migration wrapped in a transaction (rollback on failure)
- Database backed up to `{db_path}.backup` before first migration in a batch
- Dry-run mode that validates migrations without applying them
- Settings schema version tracked independently; settings migration runs alongside DB migration

#### Task 1.5 (Logging Framework) - Additional Acceptance Criteria

Add to existing acceptance criteria:

- Log file path resolved via path resolver module (no hardcoded paths)
- In dev mode: logs to project `logs/` directory
- In production: logs to `%LOCALAPPDATA%\Ground Control\logs\`
- Note: depends on Task 10.2 (path resolver) for production paths; use conditional logic until path resolver is implemented

---

## 9. Summary Assessment

### Overall Architecture: STRONG

The architecture is well-designed for a local-first desktop AI application. The two-process model, protocol-based interfaces, optional LLM layer, and Windows AppData conventions are all correct choices. The documentation is unusually thorough for a pre-implementation project.

### Packaging Readiness: GOOD with caveats

The packaging strategy (PyInstaller sidecar + Tauri installer) is the right approach, and the task breakdown covers the critical path. The main risks are CUDA DLL bloat and SmartScreen blocking. Both require active mitigation during Phase 10.

### Release Readiness: NOT YET - requires additions

The project is not release-ready, which is expected at this stage. The 5 new tasks (10.10–10.14) and 3 task modifications cover the critical gaps. The most important additions are:

1. **Single-instance enforcement** (10.10) - prevents a class of user-visible bugs
2. **GPU detection and fallback** (10.11) - prevents crashes on non-GPU machines
3. **First-run onboarding** (10.12) - without this, users will not know how to start using the app

### Recommended Implementation Order for New Tasks

1. Task 10.2 (path resolver) - unblocks correct logging, database, and model paths
2. Task 10.10 (single-instance) - prevents early testers from hitting confusing bugs
3. Task 10.11 (GPU detection) - must be in place before speech engine implementation
4. Task 10.13 (disk space) - must be in place before download manager
5. Task 10.14 (crash reporting) - valuable throughout development
6. Task 10.12 (onboarding) - can be built last, after all features exist

### Discrepancy: Nuitka vs PyInstaller

`plan.md` specifies Nuitka for Python packaging. The project chose PyInstaller instead, documented in ARCHITECTURE.md with rationale ("ecosystem maturity, broader library compatibility, and simpler CI integration"). This is the correct decision - Nuitka has better runtime performance but significantly worse compatibility with the ML library stack (faster-whisper, ctranslate2, llama-cpp-python). The discrepancy is acknowledged and does not require action.
