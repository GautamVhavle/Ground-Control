# Testing Strategy

## Coverage Target

90% code coverage across all modules.

## Test Layers

### Unit Tests

Every module has dedicated unit tests. Tests use mocks for external dependencies (audio hardware, GPU, file system).

**Backend** (`backend/tests/unit/`)

| Module          | Test Focus                                     |
| --------------- | ---------------------------------------------- |
| `config`        | Settings load, save, defaults, validation      |
| `database`      | Schema creation, CRUD operations, migrations   |
| `audio`         | Device enumeration (mocked), configuration     |
| `speech`        | Engine interface compliance, model metadata    |
| `llm`           | Provider interface compliance, pipeline toggle |
| `clipboard`     | Copy/paste operations (mocked)                 |
| `downloads`     | Progress tracking, pause/resume state          |
| `history`       | Transcript search, filtering, pagination       |
| `hotkeys`       | Key combination parsing, registration          |
| `notifications` | Notification creation and formatting           |

**Frontend** (`apps/desktop/src/**/*.test.tsx`)

| Area       | Test Focus                            |
| ---------- | ------------------------------------- |
| Stores     | State transitions, actions, selectors |
| Hooks      | Custom hook behavior                  |
| Services   | API client request/response           |
| Components | Render output, user interactions      |

### Integration Tests

Test subsystem interactions with real (but isolated) resources.

**Backend** (`backend/tests/integration/`)

| Test                 | Scope                                     |
| -------------------- | ----------------------------------------- |
| Speech pipeline      | Audio buffer → VAD → STT (requires model) |
| Hotkey pipeline      | Key capture → recording trigger           |
| Download pipeline    | HTTP fetch → file write → verification    |
| Database             | Full CRUD lifecycle with real SQLite      |
| Settings persistence | Config → SQLite → reload                  |
| Clipboard            | Copy → paste simulation                   |

### End-to-End Tests

Full application tests using Playwright.

| Test           | Steps                                       |
| -------------- | ------------------------------------------- |
| First launch   | App starts, shows empty dashboard           |
| Model download | Navigate → download → verify installed      |
| Transcription  | Record → transcribe → verify in history     |
| LLM correction | Enable LLM → transcribe → verify both texts |
| History        | Search → filter → favorite → delete         |
| Settings       | Change setting → restart → verify persisted |

### Mock update E2E

`scripts/test-update-e2e.ps1` drives the real in-app updater against a local mock feed (127.0.0.1:8799). It builds two isolated release installers (0.0.1 and 0.0.2, product "Ground Control UpdateTest") with the test-only cargo feature `update-e2e`, a slim payload and a disposable signing key. It installs 0.0.1, seeds data, then checks that a dead feed, a feed advertising 0.0.1 and a corrupted download all leave 0.0.1 running. A valid 0.0.2 must install, relaunch, stop the sidecar and worker first, and keep the data. The real install is only read, before and after, to prove it is untouched.

- `.\scripts\test-update-e2e.ps1`: automated run, exit 0 only when every check passes; report in `temp/update-test/report.md`.
- `-Manual`: install 0.0.1, serve a feed advertising 0.0.2, open the UI and wait for Enter. Reuses the built installers in `temp/update-test/installers` (still valid after `-Cleanup`); add `-SkipBuild` to fail instead of rebuilding.
- `-Cleanup`: idempotent uninstall plus removal of keys, data, overlays and served files. The installers and `installers/worker-hashes.json` (expected worker payload hashes, recomputed if missing) are kept, so repeated `-SkipBuild` runs work.
- `-Rebuild`, `-SkipBuild`, `-PreflightOnly`: control the build or stop after the safety checks.

Close Ground Control first and free ports 8741 and 8799. Run `pnpm build` in `apps/desktop` beforehand (the test build skips it).

### Performance Tests

Benchmarks with regression detection.

| Metric                   | Target                    |
| ------------------------ | ------------------------- |
| Cold startup             | < 2 seconds               |
| Warm startup             | < 1 second                |
| Idle RAM                 | < 150 MB                  |
| STT latency (base model) | < 500 ms for 5s audio     |
| LLM latency              | < 1 second for short text |
| SQLite query             | < 10 ms for history page  |

### Stress Tests

Long-running stability validation.

| Test                            | Duration/Scale                    |
| ------------------------------- | --------------------------------- |
| Continuous transcription        | 8 hours                           |
| History accumulation            | 10,000+ entries                   |
| Rapid hotkey presses            | 100 presses/minute for 10 minutes |
| Microphone disconnect/reconnect | 50 cycles                         |
| Model reload                    | 20 consecutive load/unload cycles |
| Simultaneous downloads          | 5 concurrent downloads            |

## Running Tests

```powershell
# From the repo root (activate .venv first or use the full path)
# .venv\Scripts\Activate.ps1  - or prefix every command with .venv\Scripts\python.exe -m

# All backend tests
cd backend
python -m pytest -v

# Unit tests only
python -m pytest tests/unit/ -v -m unit

# Integration tests only
python -m pytest tests/integration/ -v -m integration

# With coverage
python -m pytest --cov=groundcontrol --cov-report=html

# Frontend tests
cd apps/desktop
pnpm test:ui

# Frontend with coverage
pnpm --filter @ground-control/desktop test:coverage
```

### Browser E2E

The Playwright suite uses the Vite dev server with a mocked backend, WebSocket and Tauri IPC. It runs on every pull request as the `Frontend browser E2E` job.

```bash
pnpm --filter @ground-control/desktop exec playwright install chromium
pnpm --filter @ground-control/desktop test:e2e -- --project=chromium
```

On a fresh Linux host, install browser libraries with `playwright install --with-deps chromium`.

### Dependency security

The CI security job runs full pnpm audit, landing production npm audit, Python `pip-audit` and the Cargo OSV audit. Run the same checks locally with:

```bash
pnpm audit --audit-level=high
(cd landing-page && npm audit --omit=dev --audit-level=high)
.venv/bin/python scripts/security/osv-audit.py --ecosystem crates.io \
  --lockfile apps/desktop/src-tauri/Cargo.lock \
  --allow RUSTSEC-2026-0370,RUSTSEC-2026-0371,RUSTSEC-2026-0372
```

`CVE-2026-137940` is explicitly ignored in the Python audit because it affects Pillow `ImageMath`, which Ground Control does not use, and no fixed Pillow release is available. Remove that ignore when a patched release ships.

## Test Conventions

- Every bug fix must include a regression test
- No merge without passing tests
- Tests must not depend on network access
- Tests must not depend on specific GPU hardware
- Integration tests requiring models are marked `@pytest.mark.slow`
