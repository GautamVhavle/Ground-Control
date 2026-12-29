# Ground Control - Claude Code Development Guide

## Project Identity

Ground Control is a local-first desktop AI transcription platform for Windows and macOS (Apple Silicon).

- Tauri 2 shell + React 19 frontend + Python 3.12 FastAPI backend
- Distributed as a single installer per platform: MSI on Windows, `.app`/DMG on macOS - users never touch Python
- Free and open source under the MIT License (`LICENSE`); public repo: https://github.com/GautamVhavle/Ground-Control
- Full product specification in `plan.md`. If any decision conflicts with `plan.md`, stop and surface the conflict.

---

## Quick Reference: Commands

### Frontend (`apps/desktop/`)

```bash
pnpm dev              # Vite dev server (port 1420)
pnpm build            # Production build
pnpm lint             # ESLint
pnpm typecheck        # TypeScript strict check (no emit)
pnpm test:ui          # Vitest
pnpm tauri dev        # Full Tauri + Vite dev mode
```

### Backend (`backend/`)

```bash
python -m pytest tests/ -v           # All tests
python -m pytest tests/unit/ -v      # Unit tests only
ruff check .                         # Lint
ruff format .                        # Format
pyright                              # Type check (strict)
python -m groundcontrol                 # Run service in dev mode
```

### Build & Package

```bash
scripts/build-sidecar.ps1            # PyInstaller sidecar binary (Windows)
scripts/build-installer.ps1          # Full MSI (sidecar + Tauri)
scripts/build-portable.ps1           # Portable zip
```

### macOS (`scripts/macos/`, bash - stock macOS bash 3.2, no `pwsh` required)

```bash
scripts/macos/check-toolchain.sh     # Verify Xcode CLT, node, pnpm, uv, Rust, codesign, iconutil
scripts/macos/dev.sh                 # Start backend (.venv) + Tauri dev with health check
scripts/macos/build-sidecar.sh       # PyInstaller sidecar -> binaries/ground-control-backend-aarch64-apple-darwin + _internal
scripts/macos/build-workers.sh       # Frozen voice-worker + phonon-worker with smoke tests
scripts/macos/build-app.sh           # Full .app + .dmg via tauri build (tauri.macos.conf.json)
scripts/macos/setup-phonon-dev.sh    # Isolated .venv-phonon (torch + fermion, never touches .venv)
scripts/macos/fetch-phonon-model.sh  # Stage backend/_bundled_models/phonon-2 + SHA256SUMS
scripts/macos/fetch-kokoro-model.sh  # Stage backend/_bundled_models/kokoro-82m + SHA256SUMS
```

macOS paths: data `~/Library/Application Support/Ground Control`, cache `~/Library/Caches/Ground Control`,
logs `~/Library/Logs/Ground Control`; LaunchAgent `~/Library/LaunchAgents/com.groundcontrol.app.plist`
for start-on-login; default hotkey `alt+space` (Option+Space). Platform code lives behind
`_is_windows()` / `_is_macos()` helpers in `groundcontrol/system/paths.py` and `@/lib/platform` in the
frontend; never inline `sys.platform == ...` checks in business logic. Full guide: `docs/MACOS.md`.

---

## Architecture

```
apps/desktop/          React 19 + TypeScript + Vite + TailwindCSS + shadcn/ui
apps/desktop/src-tauri Rust - desktop shell only, no business logic
backend/groundcontrol/    Python 3.12 - FastAPI + SQLite, all AI processing
scripts/               PowerShell build scripts (Windows) + scripts/macos/ (bash, macOS)
docs/                  Architecture, development, testing, API, database docs
plan.md                Full PRD - authoritative source of truth
TASKS.md               114 implementation tasks across 10 phases
```

### Process Model

- Two processes: Tauri shell spawns Python sidecar at startup.
- Frontend communicates with backend over **WebSocket** (real-time events) and **HTTP REST** (CRUD).
- Tauri layer is a thin shell: window management, system tray, sidecar lifecycle. No business logic in Rust.
- Python sidecar owns all AI processing, audio capture, database, hotkeys, and model management.

### Module Boundary Rule

Every Python module must expose a Protocol interface. No module imports another module's concrete classes directly - only its Protocol. Frontend services follow the same rule: services are injected, not imported as singletons.

---

## Engineering Rules (Non-Negotiable)

1. Never sacrifice architecture for implementation speed.
2. Every public function, class, and module has a docstring (Python) or JSDoc comment (TypeScript).
3. Every new feature ships with unit tests before the PR is opened.
4. Strict TypeScript everywhere. No `any`, no `as unknown as X`, no `// @ts-ignore`.
5. Comprehensive Python type hints everywhere. `pyright` must pass with zero errors.
6. No duplicated logic. If the same logic appears twice, extract it.
7. Never hardcode model names, provider names, file paths, ports, or version strings.
8. Every feature works fully offline unless the user has explicitly configured a remote endpoint.
9. LLM processing is optional and **disabled by default**. The app must function without any LLM installed.
10. Privacy first: zero telemetry, zero analytics, zero data uploads, ever.

---

## Python Standards

### Type Annotations

- All function parameters and return types annotated.
- Use `from __future__ import annotations` in every file.
- Prefer `X | None` over `Optional[X]`. Prefer `list[X]` over `List[X]`.
- Collections: `Sequence` for read-only, `list` for mutable, `Mapping` for read-only dicts.
- Use `TypeAlias` for complex types. Use `TypeVar` for generic functions.
- `Final` for constants. `ClassVar` for class-level attributes.

### Protocols and Dependency Inversion

- Every injectable dependency is defined as a `Protocol` in the module's `__init__.py`.
- Concrete implementations live in separate files (e.g., `_impl.py`, `_whisper.py`).
- Callers receive Protocol instances through constructor injection only. No module-level singletons.
- Example structure:
  ```
  speech/
    __init__.py        # exports SpeechEngine Protocol
    _whisper.py        # WhisperEngine(SpeechEngine)
    _mock.py           # MockEngine(SpeechEngine) - used in tests
  ```

### Error Handling

- Define domain-specific exception classes in each module. Inherit from a base `GroundControlError`.
- Never `except Exception` without re-raising or logging with full traceback.
- Use `loguru` for all logging - never `print()` or stdlib `logging` directly.
- Distinguish recoverable errors (log and continue) from fatal errors (log and raise).
- External I/O (file, network, subprocess) always wrapped in try/except with specific exception types.

### Logging

- Use `loguru` exclusively. Import: `from loguru import logger`.
- Log levels: `DEBUG` for detailed tracing, `INFO` for lifecycle events, `WARNING` for degraded conditions, `ERROR` for failures, `CRITICAL` for unrecoverable state.
- Structured log calls: `logger.info("Event description", key=value, key2=value2)`.
- Never log sensitive user data (audio content, transcript text in DEBUG builds).
- Log file rotation and retention configured centrally in `startup/bootstrap.py`.

### Code Style

- Line length: 100 characters (matches ruff config).
- 4-space indentation.
- `ruff` for formatting and linting - run before every commit.
- Imports: stdlib → third-party → local, separated by blank lines.
- No wildcard imports (`from x import *`).
- Prefer `dataclass` or Pydantic `BaseModel` over raw dicts for structured data.

### Testing (Python)

- Test files: `tests/unit/test_<module>.py`, `tests/integration/test_<module>.py`.
- Every unit test is isolated: no filesystem, no network, no real audio devices.
- Use `pytest-mock` for mocking. Pass mocks via constructor injection - not `monkeypatch` on imports.
- Async tests use `pytest-asyncio` with `asyncio_mode = "auto"`.
- Fixtures live in `conftest.py` at the appropriate scope (root, unit/, integration/).
- Coverage target: 90% per module, 85% overall. `pytest --cov` runs in CI.
- Markers: `@pytest.mark.unit`, `@pytest.mark.integration`, `@pytest.mark.e2e`, `@pytest.mark.slow`.

### Repository Pattern (Database)

- `database/` module exposes a `Repository[T]` Protocol with `get`, `list`, `create`, `update`, `delete`.
- Each domain entity (Transcript, Recording, etc.) has its own repository Protocol and implementation.
- Repositories receive a database connection via constructor injection.
- No raw SQL in route handlers or business logic - only repository methods.
- Migrations use a versioned migration system (see `docs/DATABASE.md`). Never alter schema inline.

---

## TypeScript Standards

### Strictness

- `strict: true` in tsconfig. All strict flags enabled.
- No `any`. Use `unknown` when the type is unknown, then narrow explicitly.
- No non-null assertions (`!`) unless the value is provably non-null at the call site - add a comment explaining why.
- Explicit return types on all exported functions.
- Prefer `interface` for object shapes, `type` for unions, intersections, and aliases.

### Imports and Modules

- Path alias `@/*` maps to `src/*`. Always use alias imports, never relative `../../`.
- Barrel files (`index.ts`) only when the directory is a public API boundary.
- No circular imports. If a circular dependency appears, extract shared types to a `types/` file.

### State Management

- Zustand stores live in `src/stores/`. One store per domain (connection, recording, history, models).
- Store files export the store hook and the state type. No logic outside the store file.
- TanStack Query for all server state. Zustand for all client/UI state.
- No `useState` for data that belongs in a store or query cache.

### Services Layer

- `src/services/` contains typed API clients. Services are not global singletons - they are passed to consumers.
- HTTP client (`http.ts`) wraps all REST calls. WebSocket client (`websocket.ts`) wraps all WS events.
- Services throw typed errors, never return raw `Response` objects.
- All API response types live in `src/types/api.ts`. Never inline response types in components.

### Error Handling (Frontend)

- Never swallow errors silently. Every `catch` either re-throws, displays a user-facing message, or logs to console in dev.
- Use React Error Boundaries around page-level components.
- Query errors handled via TanStack Query `onError` / `error` state - not try/catch in components.
- Async event handlers: wrap in try/catch and surface errors to the user.

### Logging (Frontend)

- No `console.log` in committed code. Use `console.warn` and `console.error` sparingly for genuine issues.
- Dev-only debugging may use `console.debug` guarded by `import.meta.env.DEV`.

### Testing (Frontend)

- Test files: `src/test/<category>/<name>.test.ts(x)`.
- Test components with React Testing Library: query by role, label, and text - never by CSS class or test-id unless no accessible alternative exists.
- Mock external services (HTTP, WebSocket, Tauri IPC) at the service boundary, not deep inside components.
- Every new component has at minimum: renders without crashing, renders expected content, handles loading state, handles error state.
- Vitest is the runner. No Jest.

---

## Project Structure Conventions

### Backend Module Layout

Each `backend/groundcontrol/<module>/` follows this pattern:

```
__init__.py      # Public Protocol(s) and exported types only
_impl.py         # Default concrete implementation
_mock.py         # Test double (created when the module is first tested)
_routes.py       # FastAPI router for this module (if it has API endpoints)
```

### Frontend Directory Layout

```
src/
  components/          # Reusable UI components
    ui/                # shadcn/ui primitives (generated - do not hand-edit)
    <feature>/         # Feature-specific components
  pages/               # Top-level route components (one file per route)
  hooks/               # Custom React hooks (use<Name>.ts)
  stores/              # Zustand stores (<domain>.ts)
  services/            # API clients (http.ts, websocket.ts)
  types/               # Shared TypeScript types (api.ts, domain types)
  styles/              # Global CSS (globals.css only)
  test/                # Tests mirror src/ structure
    services/
    stores/
    components/
```

---

## Naming Conventions

### Python

| Thing             | Convention                       | Example                                    |
| ----------------- | -------------------------------- | ------------------------------------------ |
| Module            | `snake_case`                     | `speech_engine.py`                         |
| Class             | `PascalCase`                     | `WhisperEngine`                            |
| Protocol          | `PascalCase` (same as interface) | `SpeechEngine`                             |
| Function / method | `snake_case`                     | `transcribe_audio`                         |
| Constant          | `UPPER_SNAKE_CASE`               | `MAX_AUDIO_BUFFER_SECONDS`                 |
| Private           | leading underscore               | `_internal_state`                          |
| Test file         | `test_<module>.py`               | `test_speech_engine.py`                    |
| Test function     | `test_<behaviour>`               | `test_transcribe_returns_empty_on_silence` |

### TypeScript / React

| Thing              | Convention         | Example                 |
| ------------------ | ------------------ | ----------------------- |
| Component file     | `PascalCase.tsx`   | `RecordingButton.tsx`   |
| Hook file          | `use<Name>.ts`     | `useRecordingState.ts`  |
| Store file         | `<domain>.ts`      | `recording.ts`          |
| Service file       | `<name>.ts`        | `websocket.ts`          |
| Type / Interface   | `PascalCase`       | `TranscriptEntry`       |
| Constant           | `UPPER_SNAKE_CASE` | `WS_RECONNECT_DELAY_MS` |
| Event handler prop | `on<Event>`        | `onRecordStart`         |

---

## UI Conventions

### Design System

- **Dark theme only.** No light mode. No theme toggle.
- Color palette is defined in `tailwind.config.ts` and matches `plan.md` section 19 exactly:
  - `background`: `#09090B` - app background
  - `surface`: `#111113` - cards, panels
  - `accent` (primary): `#3B82F6` - interactive elements
  - `border`: `#27272A`
  - `foreground`: `#FAFAFA` - primary text
  - `muted-foreground`: `#A1A1AA` - secondary text
  - `destructive`: `#EF4444`
- Never use raw hex values in component code. Always use Tailwind semantic tokens.

### Component Rules

- shadcn/ui components live in `src/components/ui/`. Generated by CLI - do not hand-edit.
- Extend shadcn primitives by wrapping them, not by modifying the generated file.
- All interactive elements have keyboard focus styles (`focus-visible:ring-2 focus-visible:ring-accent`).
- All interactive elements have accessible labels (`aria-label`, `aria-labelledby`, or visible text).
- Loading states: skeleton loaders for content, spinner for actions. Never blank screens.
- Empty states: always show a helpful message and, where appropriate, a call to action.

### Layout

- Use CSS Grid for page layout. Use Flexbox for component-level alignment.
- Minimum interactive target size: 44×44px (WCAG 2.5.5).
- Font sizes: use Tailwind `text-*` scale. No arbitrary font sizes.

### Animation Conventions

- **Library**: Framer Motion exclusively. No CSS keyframe animations for interactive elements.
- **Principle**: animate meaning, not decoration. Every animation communicates state change.
- **Duration guidelines**:
  - Micro-interactions (button press, toggle): 100–150ms
  - Panel open/close: 200–250ms
  - Page transitions: 300ms
  - Never exceed 400ms for any UI animation
- **Easing**: `easeOut` for elements entering, `easeIn` for elements leaving, `easeInOut` for repositioning.
- **Respect `prefers-reduced-motion`**: wrap all animations in a check or use Framer Motion's `useReducedMotion` hook. When reduced motion is active, use instant transitions or simple opacity fades only.
- **No jank**: animate `opacity` and `transform` only. Never animate `width`, `height`, `top`, `left`, or layout-triggering properties.
- Shared layout animations via Framer Motion `layoutId` for elements that move between positions.

---

## Dependency Injection

### Python

- Bootstrap (`startup/bootstrap.py`) is the composition root. It constructs all concrete implementations and wires them together.
- Every service class receives its dependencies via `__init__` parameters with Protocol types.
- No global mutable state. No module-level singletons. No `import X; X.do_thing()` patterns.
- FastAPI dependency injection (`Depends`) used for request-scoped resources. Application-scoped resources injected at startup.

### TypeScript

- Services are instantiated in a top-level provider and passed via React Context or props.
- No direct `import { httpClient } from "@/services/http"` in components - consume via context or custom hook.
- Zustand stores are the exception: they may be imported directly as hooks.

---

## SOLID Principles - Applied

| Principle                 | How it applies                                                                                            |
| ------------------------- | --------------------------------------------------------------------------------------------------------- |
| **Single Responsibility** | Each class/component does one thing. Routers route. Repositories store. Services orchestrate. UI renders. |
| **Open/Closed**           | Extend via new Protocol implementations, not by modifying existing code. Plugin system follows this.      |
| **Liskov Substitution**   | All Protocol implementations are substitutable. Tests use mock implementations. Prod uses real ones.      |
| **Interface Segregation** | Keep Protocols narrow. `SpeechEngine` does not expose database methods.                                   |
| **Dependency Inversion**  | High-level modules depend on Protocols. Concrete classes are only referenced in the composition root.     |

---

## Documentation Requirements

### Python

- Every module `__init__.py` has a module docstring describing purpose and exported symbols.
- Every public class has a class docstring.
- Every public method has a one-line docstring (or multi-line if behaviour is non-obvious).
- Non-obvious logic gets an inline comment explaining **why**, not what.
- API endpoints documented via FastAPI's built-in OpenAPI support (summary, description, response_model).

### TypeScript

- Every exported function has a JSDoc comment with `@param` and `@returns` if not self-evident.
- Every exported type/interface has a JSDoc comment explaining its purpose.
- Every React component has a JSDoc comment on the props interface.
- No TODO comments committed to main. Convert to GitHub issues.

### Modules

- Every new backend module documents its Protocol in `docs/API.md` or the relevant doc file.
- Every new database table or migration documented in `docs/DATABASE.md`.
- Architecture decisions that deviate from the default approach get a comment or ADR.

---

## Error Handling Philosophy

### General

- Fail fast at startup for missing configuration. Never silently use defaults that hide misconfiguration.
- Distinguish user errors (show a message) from developer errors (throw / panic).
- Never expose internal error details (stack traces, file paths) in user-facing UI strings.

### Backend

- Every FastAPI route returns a typed error response model. No unhandled exceptions reaching the HTTP layer.
- Background tasks (audio capture, model inference) run in supervised contexts with error callbacks.
- Fatal errors in background tasks trigger a graceful shutdown or recovery sequence, not silent death.

### Frontend

- Failed API calls show a user-friendly error state. Always provide a retry action.
- WebSocket disconnections trigger a visible reconnecting indicator. Auto-retry with exponential backoff.
- Validation errors shown inline, near the relevant field.

---

## Distribution Constraints

- **No hardcoded paths.** All paths resolved at runtime via the path resolver module.
- **No env var assumptions.** Never assume `PYTHON_PATH`, `PATH`, or any dev tool env var exists.
- **AppData only.** User data: `%APPDATA%\Ground Control\` (roaming). Local cache: `%LOCALAPPDATA%\Ground Control\`. See `docs/ARCHITECTURE.md`.
- **Install dir is read-only.** Never write to `Program Files` at runtime.
- **Frozen detection.** Use `getattr(sys, 'frozen', False)` to branch between dev and PyInstaller.
- **Speech models bundled.** The installer ships Phonon-2 (~177 MB, staged under `backend/_bundled_models/phonon-2/` by `scripts/fetch-phonon-model.ps1` and verified against `SHA256SUMS`) plus the tiny, base and small Whisper models as `int8_float16` CTranslate2 weights (~358 MB total, stored in Git LFS under `backend/_bundled_models/`). Larger speech models and all LLM models are downloaded post-install through the app UI.
- **Torch isolation.** The Phonon worker (`phonon-worker/`, frozen separately) is the only component allowed to contain `torch`. The main sidecar `_internal` must never contain it.
- **Voice worker isolation.** The Voice Agent TTS worker (`voice-worker/`, frozen separately by `scripts/build-voice-worker.ps1`) is the only component allowed to contain `kokoro_onnx`, `phonemizer` and `espeak-ng` (GPL-3.0). The main sidecar `_internal` must never contain them, and the worker folder must ship `GPL-3.0.txt`, `NOTICE.txt` and `SOURCE-OFFER.txt`. The Kokoro-82M q8f16 model (~110 MB) is staged by `scripts/fetch-kokoro-model.ps1`.
- **Installer.** MSI only, per-machine and requiring UAC/admin approval. Existing per-user NSIS users must uninstall NSIS while preserving AppData before installing MSI. Keep `productName` unchanged and leave WiX `upgradeCode` unset so Tauri derives it from product identity.
- **Sidecar naming.** PyInstaller output: `ground-control-backend-{target-triple}.exe` (Tauri requirement).

---

## Production-Quality Expectations

Every feature shipped to `main` meets all of the following:

1. **Tests pass.** All unit tests green. Integration tests green. No skipped tests without a tracked issue.
2. **Types pass.** `pyright` zero errors. `pnpm typecheck` zero errors.
3. **Lint passes.** `ruff check` zero violations. `pnpm lint` zero warnings.
4. **Coverage.** Module coverage ≥ 90%. If a new module lands below 90%, it is not mergeable.
5. **Error paths handled.** Every external I/O operation has an error case tested.
6. **No regressions.** Run the full test suite, not just the touched module.
7. **Logging.** New code logs meaningful lifecycle events at appropriate levels.
8. **Docs updated.** If the feature adds an API endpoint, `docs/API.md` is updated. If it changes the DB schema, `docs/DATABASE.md` is updated.
9. **No debug artifacts.** No `print()`, `console.log`, commented-out code, or TODO comments.
10. **Offline.** Feature degrades gracefully with no network and no LLM model installed.

---

## Commit Philosophy

- One logical change per commit. Do not bundle unrelated fixes.
- Commit message format: `<type>(<scope>): <imperative summary>` (max 72 chars in subject).
  - Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `perf`, `style`.
  - Scope: module name (e.g., `speech`, `database`, `recording-button`).
- Body explains **why**, not what. The diff shows what.
- Never commit with `--no-verify`. If a hook fails, fix the underlying issue.
- Do not amend published commits. Create a new commit.
- Pre-commit hook runs: `ruff check`, `ruff format --check`, `pyright`, `pnpm typecheck`, `pnpm lint`.

---

## Key Invariants - Never Break These

| Invariant                          | Reason                                                |
| ---------------------------------- | ----------------------------------------------------- |
| LLM disabled by default            | Core product promise: it works without AI             |
| No telemetry, no uploads           | Privacy-first product identity                        |
| Dark theme only                    | Design specification                                  |
| Protocols at every module boundary | Testability and replaceability                        |
| No hardcoded paths                 | Required for correct PyInstaller packaging            |
| No writes to install directory     | Windows install dirs are read-only for standard users |
| No `any` in TypeScript             | Type safety is non-negotiable                         |
| Tests before merge                 | Quality gate - not a suggestion                       |
