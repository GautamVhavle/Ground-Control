# Development Guide

> **Looking for the app?** Download the Apple silicon `.dmg` from the [latest release](https://github.com/GautamVhavle/Ground-Control/releases/latest) and follow the [Mac setup guide](MACOS.md#install-apple-silicon). You can skip the developer tools below.

For development on a Mac, start with [macOS development setup](MACOS.md#development-setup). The commands below use Windows PowerShell unless marked otherwise. The Windows instructions describe development and packaging; the current public release targets Apple silicon Macs.

## Prerequisites

| Tool                          | Min Version | Install                                          |
| ----------------------------- | ----------- | ------------------------------------------------ |
| **Node.js**                   | 22.22.2 (22.x) | [nodejs.org](https://nodejs.org)              |
| **pnpm**                      | 9           | `npm install -g pnpm`                            |
| **Python**                    | 3.12        | [python.org](https://www.python.org/downloads/)  |
| **uv**                        | 0.11+       | `irm https://astral.sh/uv/install.ps1 \| iex`    |
| **Rust**                      | stable      | [rustup.rs](https://rustup.rs)                   |
| **Visual Studio Build Tools** | 2022        | Required for Tauri's Rust compilation on Windows |

> **Visual Studio Build Tools setup**: Install the **Desktop Development with C++** workload. This includes MSVC compiler, Windows SDK, and build tools needed by Tauri. (If you have Visual Studio 2022 Professional/Community, the workload is already included.)
>
> **Python environment location:** The `.venv` lives at the **repo root** (`GroundControl/.venv/`), not inside `backend/`. This is intentional - it simplifies PyInstaller packaging and path resolution.
>
> **macOS:** Commands below show Windows PowerShell paths (`.venv\Scripts\...`). On macOS use `.venv/bin/python`, `bash scripts/macos/dev.sh` and the other bash scripts; see [MACOS.md](MACOS.md).

## Initial Setup

### 1. Clone and install frontend dependencies

```powershell
git clone https://github.com/GautamVhavle/Ground-Control.git
cd Ground-Control
pnpm install
```

### 2. Set up the Python environment

```powershell
# Create venv at repo root using uv
uv venv .venv --python 3.12
.venv\Scripts\Activate.ps1

# Install backend with all feature extras + dev tools
uv pip install -e "backend/[all,dev]"
```

> **Note:** `uv` is significantly faster than `pip` for dependency resolution and installation. If you need all dependencies including PyInstaller for building, use the `build` extra instead: `uv pip install -e "backend/[build]"`

> **Extras for the Voice Agent:** `agent` (Pillow, pypdf: screenshot, image and document context) is part of `all`. `voice` (kokoro-onnx, which pulls in the GPL-licensed phonemizer and espeak-ng) is part of `dev` only. It is frozen into the separate voice worker and must never be added to `all`, because the main sidecar must not contain it. The Kokoro TTS model is downloaded on demand in the app; `scripts\fetch-kokoro-model.ps1` only stages a dev copy for the voice-worker smoke test.

### 3. Verify Rust is installed

```powershell
rustup default stable
rustup update stable
```

### About Python Package Dependencies

When you run `uv pip install -e "backend/[all,dev]"`, several packages compile native C/C++ extensions on Windows:

| Package                              | Why it needs native build     | What it needs                                  |
| ------------------------------------ | ----------------------------- | ---------------------------------------------- |
| **faster-whisper** / **ctranslate2** | Speech model inference engine | MSVC compiler (from Visual Studio Build Tools) |
| **llama-cpp-python**                 | Local LLM inference           | MSVC compiler                                  |
| **sounddevice**                      | Audio capture/playback        | Windows SDK headers                            |

All of these require the **Desktop Development with C++** workload from Visual Studio Build Tools 2022, which includes the MSVC compiler and Windows SDK.

> **Tip:** If `uv pip install` fails with compiler errors, ensure Visual Studio Build Tools 2022 is installed with the C++ workload. Run the Visual Studio Installer, select "Modify", and add the **Desktop Development with C++** workload.

---

## Running in Dev Mode

Ground Control is **two cooperating processes**. Run them in separate terminals.

**Terminal 1 - Python backend:**

```powershell
# Option A: activate the venv first, then use python directly
.venv\Scripts\Activate.ps1
python -m groundcontrol

# Option B: use the full path without activating
.venv\Scripts\python.exe -m groundcontrol

# Option C: use uv run (no activation needed, uv manages the venv automatically)
uv run --active python -m groundcontrol
```

Wait until you see **`Ground Control API ready`** before starting the frontend.

**Terminal 2 - Tauri + React frontend:**

```powershell
# From the repo root
pnpm tauri dev
```

The first Rust compilation takes 1–2 minutes. Subsequent starts are near-instant. The desktop window opens automatically.

> The frontend Vite dev server runs on **port 1420**. The backend API runs on **port 8741**. These are fixed in dev mode.

---

## Dev Mode vs Production

| Aspect         | Dev Mode                                  | Production                                                                 |
| -------------- | ----------------------------------------- | -------------------------------------------------------------------------- |
| Python runtime | Local `.venv` at repo root                | Embedded via PyInstaller sidecar binary                                    |
| Backend launch | `python -m groundcontrol` (manual)        | Tauri spawns `ground-control-backend.exe` at startup                       |
| Frontend       | Vite dev server (port 1420)               | Bundled in Tauri webview                                                   |
| Data directory | `cache/`, `logs/`, `models/` at repo root | `%APPDATA%\Ground Control\` (roaming) and `%LOCALAPPDATA%\Ground Control\` |
| Database       | `cache/groundcontrol.db`                  | `%APPDATA%\Ground Control\groundcontrol.db`                                |
| Config file    | SQLite settings table (dev defaults)      | `%APPDATA%\Ground Control\config\`                                         |

The path resolver detects frozen vs dev mode via `getattr(sys, 'frozen', False)` and adjusts all paths accordingly. Never hardcode paths.

---

## Phonon-2 Development

The Phonon 2.5 speech engine runs in a separate worker process with its own virtual environment, `.venv-phonon` (Python 3.12, `fermion-research`, PyTorch CPU fallback, and the MLX runtime on Apple Silicon). It is isolated so the main `.venv` and the PyInstaller sidecar never import `torch`, `fermion` or MLX.

```powershell
# 1. Create/update .venv-phonon (idempotent; never touches .venv)
.\scripts\setup-phonon-dev.ps1

# 2. Optional: stage a copy into backend/_bundled_models/phonon-2/ for the frozen worker smoke test
#    (the app itself downloads Phonon 2.5 English on demand by default)
.\scripts\fetch-phonon-model.ps1

# 3. Regenerate the committed speech fixture (backend/tests/fixtures/audio/en_dictation_5s.wav)
.\scripts\make-speech-fixture.ps1
```

The staged model and `.venv-phonon` are git-ignored. The fixture is synthetic (Windows SAPI) and committed.

## TinyASR Development

Telegram TinyASR runs in a separate `tinyasr-worker` process through a small typed `ctypes` wrapper around the pinned Apache-2.0 Rust runtime. The main sidecar and installer never contain TinyASR speech packs or helper weights.

```bash
bash scripts/macos/build-tinyasr.sh                       # Build libtinyasr.dylib
bash scripts/macos/build-workers.sh --tinyasr-only        # Build and stage the frozen worker

# Optional real-pack smoke test (no model files are committed)
GROUNDCONTROL_TINYASR_SMOKE_MODEL_DIR=/path/to/one-pack \
  bash scripts/macos/build-workers.sh --tinyasr-only
```

The runtime source is pinned in `native/tinyasr/` and the catalog is pinned in `backend/groundcontrol/models/_tinyasr_catalog.py`. Custom TinyASR imports accept one pack directory with `*.tzf` or `*.tzf.gz`, `silero_vad.onnx` or `.gz`, and optional `tinylid` and `tinypar` helpers. Multi-pack folders are rejected with an instruction to import one pack at a time. See [the TinyASR research note](research/tinyasr-engine.md) for upstream revisions, language counts and measured latency.

### Silent end-to-end simulation

Use the offline simulator when you want to verify latency or paste without opening the microphone or
playing audio:

```bash
.venv/bin/python -m groundcontrol.simulate --text "Please send the quarterly report." --json
.venv/bin/python -m groundcontrol.simulate --wav backend/tests/fixtures/audio/en_dictation_5s.wav --paste --json
```

`--text` writes a private macOS `say` voice file to a temporary directory; it never plays through
the speakers. The CLI runs the same `DefaultTranscriptionPipeline` (VAD, PhononEngine, clipboard and
optional paste) used by the app, prints per-stage milliseconds plus WER, and unloads the worker on
exit. Focus the destination field before running with `--paste`.

---

## Building for Production

### Step 1 - Build the Python sidecar binary

```powershell
# Ensure all build dependencies are installed (includes PyInstaller)
uv pip install -e "backend/[build]"
scripts/build-sidecar.ps1
```

Compiles the entire Python backend into a standalone `.exe` using PyInstaller, then copies the output to `apps/desktop/src-tauri/binaries/` with Tauri's required naming convention:
`ground-control-backend-x86_64-pc-windows-msvc.exe`

### Step 2 - Build the full installer

```powershell
scripts/build-installer.ps1
```

Runs the complete pipeline: sidecar → Tauri build → per-user NSIS installer (`GROUNDCONTROL_<ver>_x64-setup.exe`; there is no MSI). Output appears in `apps/desktop/src-tauri/target/release/bundle/`.

### Portable build

```powershell
scripts/build-portable.ps1
```

### Local macOS build cleanup

Release and local verification builds stage several gigabytes of regenerable output under the Tauri target directory, PyInstaller build folders and worker staging folders. Preview or remove only those generated paths with:

```bash
pnpm clean:local -- --dry-run
pnpm clean:local
```

The cleanup script never removes `/Applications/Ground Control.app`, downloaded model caches, `.venv`, `node_modules` or tracked landing-page assets.

Creates a `.zip` that can be extracted and run from any directory - no installation required.

---

## Code Quality

All quality checks must pass before merging. The pre-commit hook runs them automatically.

### Frontend

```powershell
pnpm lint          # ESLint
pnpm typecheck     # TypeScript strict check (no emit, must be zero errors)
pnpm test          # Vitest unit tests
```

### Backend

```powershell
ruff check backend/          # Lint (zero violations required)
ruff format --check backend/ # Format check
pyright                      # Type check - strict mode, zero errors required
python -m pytest tests/ -v   # Full test suite
python -m pytest tests/unit/ --cov=groundcontrol --cov-fail-under=85
```

---

## Testing

### Backend Test Structure

```
tests/
  unit/           # Isolated unit tests - no filesystem, network, or real hardware
  integration/    # Subsystem tests with real (isolated) resources
  e2e/            # Full application tests via Playwright
  benchmarks/     # Performance regression tests
```

Run specific layers:

```powershell
pytest tests/unit/ -v -m unit
pytest tests/integration/ -v -m integration
pytest tests/ -v -m "not slow"        # Skip model-loading tests
pytest tests/ -v --cov=groundcontrol     # With coverage report
```

### Frontend Test Structure

```
src/test/
  services/      # API client tests
  stores/        # Zustand store tests
  components/    # React component tests
```

```powershell
pnpm test            # Run all Vitest tests
pnpm test --watch    # Watch mode during development
```

### Coverage Targets

| Scope                | Target |
| -------------------- | ------ |
| Per-module (backend) | ≥ 90%  |
| Overall backend      | ≥ 85%  |
| Frontend components  | ≥ 80%  |

---

## Code Conventions

### Backend Module Layout

Every `backend/groundcontrol/<module>/` follows this structure:

```
__init__.py      # Public Protocol(s) and exported types only
_impl.py         # Default concrete implementation
_mock.py         # Test double (created alongside the first test)
_routes.py       # FastAPI router (if the module has HTTP endpoints)
```

Callers only ever depend on the Protocol in `__init__.py` - never on the concrete implementation directly.

### Frontend Structure

```
src/
  components/ui/      # shadcn/ui primitives - generated, do not hand-edit
  components/<feat>/  # Feature-specific components
  pages/              # One file per sidebar page
  hooks/              # use<Name>.ts custom hooks
  stores/             # Zustand stores - one file per domain
  services/           # http.ts, websocket.ts API clients
  types/              # api.ts and shared TypeScript types
  test/               # Mirrors src/ structure
```

### Adding shadcn/ui Components

```powershell
cd apps/desktop
npx shadcn@latest add button
npx shadcn@latest add dialog
```

Components install into `src/components/ui/`. Extend them by wrapping - never by editing the generated file.

---

## Git Workflow

| Branch pattern        | Purpose                       |
| --------------------- | ----------------------------- |
| `main`                | Always deployable - protected |
| `feat/<description>`  | New features                  |
| `fix/<description>`   | Bug fixes                     |
| `chore/<description>` | Build, deps, config changes   |
| `docs/<description>`  | Documentation only            |

**Commit format:** `<type>(<scope>): <imperative summary>` (max 72 chars)

Types: `feat` · `fix` · `refactor` · `test` · `docs` · `chore` · `perf`

Example: `feat(llm): add Azure OpenAI provider with credential validation`

---

## Environment Variables

No environment variables are required for local development. All configuration is managed through the Settings UI and stored in SQLite. Never hardcode credentials, model names, ports, or file paths - use the configuration system.

### Data directory overrides (testing only)

`GROUNDCONTROL_LOCAL_APPDATA_DIR` and `GROUNDCONTROL_ROAMING_APPDATA_DIR` replace the local (`%LOCALAPPDATA%\Ground Control`) and roaming (`%APPDATA%\Ground Control`) roots, so an isolated install never touches real user data. Each is used as the root itself and only when it is a non-empty absolute path; a relative value is ignored with a warning. In frozen builds the database, config, logs, models and cache all derive from these two roots; in dev mode only the database, models and cache follow the local root.

The Tauri shell does not clear the environment, so the sidecar inherits both variables. A shell built with `--features update-e2e` (never used for releases) refuses to start unless both are set, and accepts `--update-e2e-check` / `--update-e2e-install` with `--update-e2e-out <absolute file>` from a second invocation, which the single-instance plugin forwards to the running app. See the module comment in `apps/desktop/src-tauri/src/updater.rs`.

---

## Common Development Tasks

### Reset the local database

```powershell
Remove-Item cache/groundcontrol.db -ErrorAction SilentlyContinue
# Restart the backend - it will recreate the schema on startup
```

### Check what's running on the backend port

```powershell
netstat -ano | findstr ":8741"
```

### Watch backend logs in real time

The backend logs to `logs/` by default. In dev mode, logs also stream to stdout. Use `--log-level debug` for verbose output:

```powershell
.venv\Scripts\python.exe -m groundcontrol --log-level debug
```

### Rebuild just the Tauri shell (no sidecar)

```powershell
cd apps/desktop
pnpm tauri build -- --no-bundle
```
