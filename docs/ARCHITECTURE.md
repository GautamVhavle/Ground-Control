# Architecture

> This document describes the technical design of Ground Control - intended for contributors, maintainers, and anyone who wants to understand why the system is built the way it is.

## System Overview

Ground Control is a **two-process desktop application** distributed as a single installer per platform (MSI on Windows, `.app`/DMG on macOS). End users install it like any other application - no Python, no Rust, no developer tooling required. Platform-specific paths, clipboard, hotkeys, login item and diagnostics live behind platform helpers (`groundcontrol/system/paths.py`, `_clipboard_macos.py`, `startup_registration.py`, frontend `@/lib/platform`); see [MACOS.md](MACOS.md).

| Process            | Technology            | Responsibility                                                    |
| ------------------ | --------------------- | ----------------------------------------------------------------- |
| **Tauri Shell**    | Rust + React 19       | Window, system tray, sidecar lifecycle, native OS integration     |
| **Python Backend** | Python 3.12 + FastAPI | All AI workloads, audio capture, hotkeys, database, configuration |

The Python backend is embedded - packaged via PyInstaller into a standalone `.exe` sidecar binary. Users never see or interact with Python directly.

```
┌──────────────────────────────────────────────────────────┐
│                     Windows Installer                    │
│  Installs to: C:\Program Files\Ground Control\              │
│                                                          │
│  ┌────────────────────────────────────────────────────┐  │
│  │               Tauri Shell (Ground Control.exe)         │  │
│  │  ┌──────────────────────────────────────────────┐  │  │
│  │  │            React 19 Frontend                 │  │  │
│  │  │  Pages · Components · Stores · Hooks         │  │  │
│  │  └──────────────────┬───────────────────────────┘  │  │
│  │                     │ WebSocket + HTTP              │  │
│  │  ┌──────────────────┴───────────────────────────┐  │  │
│  │  │  Tauri Rust Layer                            │  │  │
│  │  │  (tray, window, sidecar, process lifecycle)  │  │  │
│  │  └──────────────────────────────────────────────┘  │  │
│  └────────────────────────────────────────────────────┘  │
│                         │                                │
│               Sidecar Process Launch                     │
│                         │                                │
│  ┌────────────────────────────────────────────────────┐  │
│  │      Embedded Python Backend (sidecar binary)     │  │
│  │      Bundled via PyInstaller - standalone .exe     │  │
│  │                                                    │  │
│  │  ┌─────────┐ ┌──────────┐ ┌──────────────────┐   │  │
│  │  │  Audio   │ │ Hotkeys  │ │   Speech Engine  │   │  │
│  │  │ Manager  │ │ Manager  │ │  (faster-whisper) │   │  │
│  │  └────┬─────┘ └────┬─────┘ └───────┬──────────┘   │  │
│  │       │            │               │               │  │
│  │  ┌────┴────────────┴───────────────┴────────────┐ │  │
│  │  │           Processing Pipeline                │ │  │
│  │  │  Audio → VAD → STT → [LLM] → Clipboard      │ │  │
│  │  └────────────────────┬─────────────────────────┘ │  │
│  │                       │                           │  │
│  │  ┌────────────────────┴─────────────────────────┐ │  │
│  │  │  SQLite · Config · Logging · Downloads       │ │  │
│  │  └──────────────────────────────────────────────┘ │  │
│  └────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────┘
```

### System Overview (Mermaid)

```mermaid
flowchart TB
    subgraph Windows_Installer["Windows Installer"]
        A[Ground Control.exe<br/>Tauri Shell]:::ui -->|WebSocket + HTTP| B[Sidecar: ground-control-backend.exe<br/>FastAPI]:::be
        A --> C[React 19 Frontend]:::ui
        B --> D[(SQLite DB)]:::data
        B --> E[Audio • VAD • STT • LLM]:::proc
    end

    classDef ui fill:#0ea5e9,stroke:#0ea5e9,color:#fff
    classDef be fill:#22c55e,stroke:#22c55e,color:#fff
    classDef data fill:#a855f7,stroke:#a855f7,color:#fff
    classDef proc fill:#f59e0b,stroke:#f59e0b,color:#000
```

## Distribution Model

### What Ships in the Installer

| Component                    | Bundled? | Notes                                |
| ---------------------------- | -------- | ------------------------------------ |
| Tauri shell (Ground Control.exe) | Yes      | Main application executable          |
| Embedded Python backend      | Yes      | PyInstaller-built sidecar binary     |
| Python runtime (3.12)        | Yes      | Embedded inside sidecar binary       |
| Python dependencies          | Yes      | All pip packages frozen into sidecar |
| Native DLLs (CUDA, etc.)     | Yes      | Required runtime libraries           |
| SQLite                       | Yes      | Bundled with Python stdlib           |
| Application assets           | Yes      | Icons, tray icon, default configs    |
| Phonon worker (torch + fermion) | Yes   | Frozen separately in `phonon-worker/`, about 504 MB on disk |
| TinyASR worker (Rust SIMD + Python ctypes) | Yes | Frozen separately in `tinyasr-worker/`, about 33 MB on disk; no speech packs included |
| Speech and voice models      | **No**   | Downloaded on demand when the user selects one (Phonon, TinyASR, Whisper, Kokoro-82M) |
| LLM models                   | **No**   | Downloaded post-install by user      |
| Third-party notices          | Yes      | `resources/THIRD_PARTY_NOTICES.txt` |

No speech or voice model ships in the installer. Catalog models are downloaded on demand into the managed models directory (`~/Library/Caches/Ground Control/models/speech/<dir_name>` on macOS) with pinned URLs, sizes and SHA-256 digests. The main sidecar has no PyTorch dependency; voice activity detection runs on the ONNX Silero model shipped inside `faster-whisper`. Torch lives only in the Phonon worker. TinyASR gzip files are unpacked into a temporary directory while loading, then removed immediately.

### What Is NOT Bundled

- All speech models (Phonon, Telegram TinyASR and Whisper) - downloaded on demand after a per-Mac compatibility check; only the chosen model is fetched
- The Kokoro-82M voice model and voices pack - downloaded on demand from the Voice section
- LLM models (GGUF files) - downloaded on demand
- CUDA Toolkit - users install GPU drivers themselves; we bundle only the runtime DLLs we need

### Installer Output

The build system produces:

| Artifact          | Format        | Purpose                            |
| ----------------- | ------------- | ---------------------------------- |
| Windows installer | `.exe` (NSIS) | Per-user install, no admin rights  |
| Portable build    | `.zip`        | Run from any directory, no install |

There is no MSI: the installer is NSIS only with `installMode: currentUser`.

## Process Architecture

### Startup Sequence

```
User launches Ground Control.exe (or Windows starts it at login)
    │
    ├── Tauri initializes window + tray icon
    │
    ├── Tauri spawns sidecar: ground-control-backend.exe
    │       │
    │       ├── Python backend initializes
    │       ├── Reads config from AppData
    │       ├── Opens/creates SQLite database
    │       ├── Starts FastAPI on localhost:<port>
    │       ├── Reports ready via stdout
    │       └── Loads the speech model, VAD and (if enabled) LLM on background threads
    │
    ├── Tauri polls /api/health until backend responds
    │
    └── Frontend connects via WebSocket + HTTP
```

### Background Model Loading

The API is ready before any model is. The FastAPI lifespan registers a `ModelWarmupCoordinator` (`speech/_startup.py`) and returns immediately:

- The Whisper model loads on a `model-loader` thread. The VAD preload and, when LLM post-processing is enabled, the provider initialisation run as separate startup tasks on their own daemon threads. A failing task is logged and does not stop the others.
- `WhisperEngine.load()` ends with a short warm-up inference, so the first dictation does not pay the first-call cost. A failed warm-up on CPU only logs a warning.
- Startup loads and `POST /api/speech/load` / `unload` share one slot, so they never overlap. A request while a load is running returns 409.
- `GET /api/health` reports `speech_model` (`idle`, `loading`, `ready`, `error`), and the coordinator broadcasts `speech_model_loading`, `speech_model_loaded` and `speech_model_error`. The Dashboard shows "Loading model…" and Speech Models shows a banner while it loads.
- The transcription pipeline waits on a `speech_ready` check (up to 30 s). If the model is still loading after that, or failed to load, the recording is dropped and `pipeline_skipped` is broadcast with reason `model_loading` or `model_error`. A hotkey press shortly after launch therefore transcribes once the model is ready.

### Startup Registration (Windows)

Ground Control supports "Start on login" via the standard user Run key:

- Registry key: `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`
- Value name: `Ground Control`
- Value data: absolute path to `Ground Control.exe`

Behavior
- Toggling `general.start_on_login` (via Settings or API) writes/removes this registry value immediately.
- On application startup, the backend verifies the registry state and reconciles differences back into the database (e.g., if the user disabled startup from Task Manager → Startup Apps).
- The entry appears in Task Manager → Startup and in Settings → Apps → Startup as "Ground Control".

#### Startup Sequence (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    participant User
    participant Tauri as Ground Control.exe
    participant Sidecar as ground-control-backend.exe
    participant API as FastAPI
    participant UI as React Frontend

    User->>Tauri: Launch app (or Windows login)
    Tauri->>Sidecar: Spawn sidecar process
    Sidecar->>API: Start server on localhost:<port>
    Tauri->>API: Poll /api/health until OK
    Tauri-->>UI: Create window + tray
    UI->>API: Connect WebSocket + initial HTTP
```

### Shutdown Behavior

- **Window close**: GUI hides to tray. Backend continues running.
- **Tray → Quit**: Tauri stops the sidecar and its Phonon worker (see [Auto-update and shutdown](#auto-update-and-shutdown)), then exits.
- **Backend crash**: Tauri detects sidecar exit, restarts it (up to 3 retries).
- **System shutdown**: Windows sends close signal; Tauri stops the sidecar as part of exiting.

### Auto-update and shutdown

The Rust shell owns two things that must never be left half-done: stopping the sidecar and replacing the installed app.

**Sidecar shutdown.** `src/sidecar.rs` keeps the sidecar's `CommandChild` in managed state (`SidecarSlot`). The backend has no graceful-shutdown endpoint, so the shell force-stops it:

- on `RunEvent::Exit` (tray Quit, last window exit, system shutdown) and in the updater's `on_before_exit` hook the shell sets a `shutting_down` flag, runs `taskkill /T /F` on the sidecar PID so the Phonon worker dies with it, then calls `kill()`;
- the flag also makes the supervisor loop stop restarting, and a sidecar spawned while exit is in progress is killed immediately;
- a restart after a crash or health failure only does a plain `kill()`; the worker exits on its own when its stdin closes.

**Updates.** `src/updater.rs` uses `tauri-plugin-updater` and `tauri-plugin-opener` from Rust only; the webview gets no updater or opener permission and reaches them through three commands. Production Settings uses only `open_release_page`; the check/install commands remain for isolated P5.4 signed-updater regression tests:

| Command             | Behaviour                                                                                                                                                                                        |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `check_for_update`  | Regression-test command. Fetches `latest.json` (10 s timeout); a successful check with no update returns `null`, while failures return a fixed user-safe error. |
| `install_update`    | Regression-test command. Needs a prior successful check, verifies the minisign signature, then starts the passive NSIS installer after stopping the sidecar and worker. |
| `open_release_page` | Production Settings action. With `version = null`, opens `https://github.com/GautamVhavle/Ground-Control/releases` in the default browser. Version URLs (`.../releases/tag/vX.Y.Z`) remain safely constructed in Rust for regression coverage. |

The app does not check the feed on startup or from Settings. Users review the release and sign in through their browser if required, then download and run the per-user NSIS setup manually. `UpdateInfo` serialises as `{version, current_version, notes, pub_date, release_url}` for regression testing. `install_update` errors are short, user-safe strings; details go to stderr only. The state lock is never held across an await, and a second concurrent install is refused.

The updater is configured in `tauri.conf.json`: `bundle.createUpdaterArtifacts`, `plugins.updater.pubkey`, one HTTPS endpoint (`https://github.com/GautamVhavle/Ground-Control/releases/latest/download/latest.json`) and `windows.installMode: "passive"`. The installer stays per-machine MSI with passive install, so the update needs no elevation. The release host is GitHub Releases: `RELEASES_PAGE_URL` in `updater.rs`, the endpoint in `tauri.conf.json` and `$UPDATE_RELEASES_BASE_URL` in `scripts/new-update-manifest.ps1` must change together (a unit test checks the first two). Updater artifacts are signed with a dedicated minisign key, which is unrelated to Authenticode (see `CODE_SIGNING.md`).

### GUI Independence

The Python backend runs as an independent process. Closing the GUI window does **not** stop the backend service. The backend continues:

- Listening for hotkeys
- Capturing and transcribing audio
- Serving the API on localhost

The user can re-open the window from the system tray at any time.

### Hotkey Threading

The pynput keyboard hook thread only tracks key state. Registered press/release callbacks are queued on a single `hotkey-worker` thread, so slow work (audio stream start, clipboard, VAD) never delays the Windows low-level hook, and press → release → cancel order is preserved. The pynput modifier-key map is built once and cached, not rebuilt for every key event.

Hotkey release and `/api/recording/stop` submit transcription to one application-owned `PipelineSession`. Its single worker serialises model inference and clipboard operations, so a second dictation waits for the first. The pipeline instance is resolved per run. The session publishes the result over WebSocket (waiting up to 1 s for delivery) before persisting the transcript; database failures do not withhold the result from listeners. Streaming progress and segment pasting work from either entry point. Auto-paste waits for the hotkey modifiers to be released (up to 300 ms), then applies `clipboard.paste_delay_ms`.

## Windows Directory Layout

Ground Control follows Windows conventions for file placement:

```
%LOCALAPPDATA%\Ground Control\ (install directory, per-user NSIS - read-only at runtime)
└── (install dir)/
    ├── Ground Control.exe              # Tauri shell
    ├── ground-control-backend.exe      # PyInstaller sidecar binary
    ├── resources/                  # THIRD_PARTY_NOTICES.txt
    ├── _internal/                  # Sidecar runtime files (no torch; no models)
    └── phonon-worker/              # Frozen Phonon worker (torch + fermion)
        ├── ground-control-phonon-worker.exe
        └── _internal/

AppData/Local/Ground Control/           # Machine-local data
├── models/                         # Downloaded AI models
│   ├── speech/                     # Catalog models: phonon-2, tiny, base, small, kokoro-82m
│   └── llm/                        # GGUF model files
├── cache/                          # Temporary/cache files
└── logs/                           # Application logs

AppData/Roaming/Ground Control/         # Roaming user data
├── groundcontrol.db                   # SQLite database
└── config/                         # User configuration overrides
```

### Path Resolution Rules

1. **Never hardcode paths.** All paths are resolved at runtime.
2. Install directory: detected from executable location.
3. User data: resolved via Windows `KNOWNFOLDERID` APIs (`FOLDERID_LocalAppData`, `FOLDERID_RoamingAppData`).
4. Models directory: configurable in settings, defaults to `AppData/Local/Ground Control/models/`.
5. Database path: `AppData/Roaming/Ground Control/groundcontrol.db`.
6. Log directory: `AppData/Local/Ground Control/logs/`.

## Communication

- **WebSocket**: Real-time events (recording status, transcription results, progress updates)
- **HTTP REST**: CRUD operations (settings, history, model management)
- The backend runs a FastAPI server on a local port (default 8741, configurable)
- Port conflicts: if default port is taken, backend scans upward and reports chosen port via stdout
- Broadcasts send to all clients concurrently, each send bounded by a 1 s timeout. A client that is slow or gone is closed and dropped, and per-connection ordering is preserved.
- `vad_result` events come from a `vad-monitor` worker that ticks at 10 Hz and emits only when the probability moves by 0.02 or more, or every 500 ms, instead of once per audio chunk.
- Route handlers that never await are plain `def` (run on FastAPI's threadpool, for example model import and delete), and blocking work in the remaining async routes (startup-registry writes, settings persistence, capture stop, speech load/unload) runs through `asyncio.to_thread`, so the event loop that serves WebSocket traffic is not blocked.
- The Tauri webview enforces a production CSP (`default-src 'self'`, `connect-src` limited to the backend on `127.0.0.1`/`localhost:8741` plus Tauri IPC). A separate `devCsp` additionally allows the Vite dev server on port 1420. The CSP pins the default backend port; a custom port is blocked by `connect-src`.

## Module Design Principles

Every module exposes an abstract interface. Implementations are injected, never directly imported.

```
SpeechEngine (Protocol)
    ├── WhisperEngine
    ├── ParakeetEngine (future)
    └── ...

LLMProvider (Protocol)
    ├── LlamaCppProvider
    ├── OllamaProvider
    ├── OpenAICompatibleProvider
    └── ...
```

## Phonon 2.5 Worker

Phonon 2.5 English (English-only) runs in its own process so that MLX, `torch` and `fermion` never load into the main sidecar. Apple Silicon uses Fermion's MLX engine on Metal; other supported platforms use the CPU engine. `PhononEngine` (`groundcontrol/speech/_phonon.py`) is a `SpeechEngine` that talks to `groundcontrol_phonon_worker` through a `WorkerTransport`.

```
sidecar (no torch)                         phonon worker (torch + fermion)
PhononEngine ── WorkerTransport ── pipes ── groundcontrol_phonon_worker
                 (stdin / stdout frames)    stderr -> sidecar debug log
```

**Framed protocol** (`groundcontrol_phonon_worker.protocol`, stdlib + numpy only; the worker's stdout carries protocol frames only). Each frame is a little-endian `uint32` header length, a UTF-8 JSON header, then an optional binary payload whose byte length is declared in the header. Audio is little-endian float32, 16 kHz, mono. Version: `PROTOCOL_VERSION = 1`.

| Request       | Header fields                         | Success response                                                                          |
| ------------- | ------------------------------------- | ----------------------------------------------------------------------------------------- |
| `hello`       | -                                     | `ok`, `protocol`, `worker_version`, `fermion_version`                                     |
| `load`        | `model_dir`, `threads`                | `ok`, `load_ms`, `threads`, `kernel_tier`, `runtime`                                      |
| `transcribe`  | `request_id`, `sample_rate`, `samples` + audio payload | `ok`, `request_id`, `text`, `decode_ms`, `audio_seconds`, `segments`, `words`, `truncated` |
| `shutdown`    | -                                     | `ok`                                                                                      |

A failure is `{"ok": false, "error": {"type": ..., "message": ...}}`.

**Transport Protocol** (constructor-injected into the engine, so tests use a fake):

```python
class WorkerTransport(Protocol):
    is_alive: bool                      # property
    pid: int | None                     # property
    def start(self) -> None: ...        # PhononUnavailableError if the process cannot be created
    def request(self, header, payload, timeout) -> tuple[dict, bytes]: ...  # WorkerCrashedError
    def stop(self) -> int | None: ...   # close stdin, wait 3 s, kill; returns the exit code
```

`SubprocessWorkerTransport` is the default implementation: one long-lived stdout reader thread feeds a queue, so a request never creates a thread. A timeout, EOF, broken pipe or malformed frame kills the worker and raises `WorkerCrashedError`.

**Restart policy.** A crashed request raises `WorkerCrashedError` to its caller. The next request respawns the worker, re-sends `hello` and `load`, and succeeds. A second consecutive failure (crash or failed respawn) puts the engine in an error state: `is_loaded()` is false and requests raise `SpeechError` until `load()` is called again. A successful request resets the failure count. Request timeout is `max(30 s, 3 x audio duration)`.

**Worker command** (`resolve_phonon_worker_command()` in `groundcontrol/system/paths.py`): frozen builds run `<install dir>/phonon-worker/ground-control-phonon-worker.exe`; development runs `<repo>/.venv-phonon/Scripts/python.exe -m groundcontrol_phonon_worker`. It returns `None` when the worker is not installed. The worker environment comes from `build_worker_env()` (`FERMION_DEVICE=mlx` on Apple Silicon and `cpu` elsewhere, `FERMION_CPU_THREADS`, `FERMION_P2_FAST` disabled for the MLX compatibility path, `FERMION_CACHE_DIR`, `FERMION_P2_PLANE_CACHE=0`, `HF_HUB_OFFLINE=1`, `PYTHONIOENCODING=utf-8`).

**Routing, default and fallback.** `get_speech_engine()` returns a `RoutingSpeechEngine` (`groundcontrol/speech/_router.py`) that owns `WhisperEngine`, `PhononEngine` and `TinyAsrEngine` instances and picks one per model id (`phonon-*` to Phonon, `tinyasr-*` to TinyASR, `whisper-*` to Whisper). `TinyAsrEngine` reuses the framed Phonon worker transport and starts the isolated `groundcontrol_tinyasr_worker`, which loads the pinned Rust library through typed `ctypes` bindings. It reports CPU-only `int4-simd` metadata, forwards the selected language, returns model-reported languages and never hosts the MLX polish model. Routing resolves the target engine before unloading anything, and unloads the other engine before loading, so only one engine is resident. At startup the coordinator loads the persisted model (`phonon-2.5-en` by default on fresh installs; bare ids such as `base` are normalised to `whisper-base`). If that load fails and it is not already the fallback, it logs `Speech model fallback: <id> failed (<reason>) → whisper-small`, loads the fallback and reports `fallback_from` in the loaded payload. The persisted setting is never overwritten. `PhononEngine.load` finishes with a five-second silent warm-up so MLX compiles the typical dictation shape before the first real request. The API is healthy before the speech load completes.

## Voice Agent and Voice Worker

The **Ground Control Voice Agent** (`voice_agent` transformation) answers spoken questions out loud with local, streaming Kokoro-82M text-to-speech and remembers the recent conversation. Speech synthesis and playback run in a separate **voice worker** process. That process isolates native crashes (onnxruntime, espeak-ng), and it keeps the GPL-licensed phonemizer and espeak-ng out of the sidecar.

```
sidecar                                                voice worker (kokoro-onnx + espeak-ng)
RecordingController ─► PipelineSession ─► VoiceAgentService ─► SubprocessVoiceEngine ══pipes══► groundcontrol_voice_worker
  (hotkey / REST)       (VAD + STT only)    LLM stream_chat →        (supervise, restart,        synth thread → PCM queue →
                                            SentenceChunker →         idle unload)                sounddevice OutputStream
                                            speak(chunk)            ◄══ events (started, level, finished)
```

**Turn flow:**
1. On hotkey press, the `RecordingController` runs its before-start hooks: barge-in (stop speaking) and warming the voice engine. It then captures the clipboard in the background (`ContextSnapshotStore`: text, screenshots, images, documents) and opens the microphone.
2. On release, the pipeline runs VAD and STT only. In `voice_agent` mode the LLM and clipboard stages are skipped: nothing is copied or pasted.
3. `PipelineSession` hands the result to `VoiceAgentService.ask()`. The service builds the chat messages: system prompt, the last N exchanges from `ConversationMemory`, the question, fresh context and images.
4. The answer streams from `ChatLLMProvider.stream_chat()`. Deltas go to the UI (`agent_response_delta`) and to the `SentenceChunker`.
5. The chunker emits a short first chunk, then chunks that grow about 1.2× each. Because the worker synthesises chunk *n+1* while chunk *n* plays at RTF ≈ 0.75, playback stays gapless.
6. The worker reports `utterance_started`, `level` and `utterance_finished`. The service forwards them as `agent_speech_*` events, stores the exchange in `agent_turns` and in History, and logs the metrics (`stt`, `ttft`, `first_audio`, `total`).

**Voice worker protocol** (`groundcontrol_voice_worker.protocol`, frames from the shared `groundcontrol_ipc.framing` codec). It is event-driven: the sidecar sends the ops `hello`, `load`, `speak{utterance_id, seq, text, voice, speed, lang, final}`, `stop`, `set_output`, `replay` and `shutdown`. The worker emits `hello`, `ready`, `chunk_synthesized`, `utterance_started`, `chunk_started`, `level`, `utterance_finished` and `error`. No PCM crosses the pipe. Any utterance that cannot play always ends with `utterance_finished{interrupted: true}`, so callers never wait forever.

**Model:** `model_q8f16.onnx` (82 MB) and `voices-v1.0.bin` (27 MB), downloaded on demand into `models/speech/kokoro-82m/` when the user downloads it in **Speech Models → Voice** and verified against the pinned SHA-256 digests. The model must be loaded with `ORT_ENABLE_BASIC`, because `ORT_ENABLE_ALL` crashes onnxruntime natively. onnxruntime ≥ 1.31 is required (about 3.8× faster than 1.27 for this model).

**Supervision:** `SubprocessVoiceEngine` starts the worker lazily: when the mode is activated, on a hotkey press in agent mode, or at startup when the mode is active. An unexpected exit interrupts in-flight utterances and is restarted with backoff (1 s, 3 s, 9 s; at most 3 restarts per 5 minutes). After 15 minutes without speech the worker is unloaded.

**Worker command** (`resolve_voice_worker_command()`): frozen builds run `<install dir>/voice-worker/ground-control-voice-worker.exe`; development runs `<repo>/.venv/Scripts/python.exe -m groundcontrol_voice_worker`. Try it with `python -m groundcontrol.voice --say "Hello"`.

## Frontend Architecture

- **React 19** with function components
- **Zustand** for client state (UI state, connection status)
- **TanStack Query** for server state (settings, history, models)
- **Framer Motion** for all animations
- **shadcn/ui** + **Radix UI** for components
- Dark theme only (palette defined in plan.md section 19)
- All pages except the Dashboard are `React.lazy` chunks, rendered inside a page-level error boundary with a skeleton fallback
- `LazyMotion` wraps the app and all components use `m.*`; the overlay windows have their own entry points, a lean `overlay.css` and a reused `WebSocketClient`
- TanStack Query uses a 30 s `staleTime`. The connection store is the single source of backend up/down state, and WebSocket events invalidate the relevant query keys instead of components polling
- The Productivity page reads `GET /api/history/stats` (aggregated in SQL) rather than fetching transcript rows
- The splash screen closes as soon as the backend reports healthy (minimum 0.8 s, maximum 5 s)

## Data Flow

### Transcription Pipeline (default mode)

```
Hotkey Press → Audio Buffer → Silero VAD → Speech Model → Clipboard → SQLite
```

### Transcription Pipeline (LLM enabled)

```
Hotkey Press → Audio Buffer → Silero VAD → Speech Model → LLM → Clipboard → SQLite
```

The LLM step is completely optional and disabled by default. If the LLM fails, the raw transcript is used.

### Voice Activity Detection

The VAD is Silero, run as an ONNX model through `onnxruntime` via `faster_whisper.vad`. The model file ships inside the `faster-whisper` package, so there is no `torch`, `silero-vad` or PyTorch dependency anywhere in the backend. Detection works on 16 kHz audio; `filter_speech` pads speech segments by 200 ms. The pipeline honours the VAD enabled and sensitivity settings. Audio at other sample rates goes through one shared anti-aliased `resample()` (`audio/_resample.py`).

### Runtime Caching and Reuse

- **GPU detection** uses ctranslate2 plus `nvidia-smi` (no torch) and is computed once per process; `refresh_gpu_info()` clears the cache.
- **Audio device listing** serves a cached snapshot (2 s TTL) and only rescans PortAudio when no capture or playback stream is active.
- **LLM providers** (HTTP) keep one persistent `httpx.Client`, created lazily and closed on shutdown. Ollama requests send `keep_alive=30m` so the model stays loaded between dictations.
- **Compute type** for a speech model is derived from the weight dtype stored in `model.bin`: CPU runs int8; CUDA runs int8_float16 for int8 weights and float16 for the downloaded fp16 Whisper weights.

### Logging

Logging uses loguru with a console sink and a rotating file sink (daily rotation, 30 days retention). The file sink writes through loguru's queue (`enqueue=True`) and its level comes from `advanced.log_level` (default `INFO`). Logs are no longer written to SQLite; the `logs` table was dropped by migration `0002_drop_logs_table` (see `DATABASE.md`). The log buffer is flushed on shutdown.

### Desktop Shell Build

The Rust release profile uses LTO, a single codegen unit, `opt-level = "s"`, `panic = "abort"` and stripped symbols. The updater and opener plugins are registered in Rust only, so the capability file grants the webview no updater or opener permission; it keeps `shell:allow-open` (http(s), mailto and tel links) plus sidecar spawn permissions.

## File Structure

See `plan.md` section 5 for the canonical folder structure. Key directories:

| Directory                 | Purpose                      |
| ------------------------- | ---------------------------- |
| `apps/desktop/`           | Tauri + React frontend       |
| `apps/desktop/src-tauri/` | Rust layer for desktop shell |
| `backend/groundcontrol/`     | Python backend package       |
| `backend/tests/`          | Python test suite            |
| `scripts/`                | Build and packaging scripts  |
| `docs/`                   | Project documentation        |

## Key Design Decisions

1. **Python sidecar, not Rust backend**: The AI/ML ecosystem (faster-whisper, llama-cpp-python, ONNX Silero VAD) is Python-native. Using Python avoids complex FFI bindings.
2. **Embedded Python via PyInstaller**: The Python runtime and all dependencies are frozen into a standalone executable. Users never install or configure Python. PyInstaller was chosen over Nuitka for ecosystem maturity, broader library compatibility, and simpler CI integration.
3. **WebSocket for real-time**: Audio status, recording state, and transcription results need sub-100ms delivery.
4. **SQLite for persistence**: Single-file database, no server needed, excellent for local-first apps.
5. **Modular engines**: Speech and LLM engines implement protocols, allowing hot-swapping without restart.
6. **LLM is optional**: The app must work perfectly without any LLM. This is a hard architectural constraint.
7. **GUI independence**: Closing the window does not stop the background service. The backend is a separate process managed by Tauri's sidecar system.
8. **AppData separation**: User data lives in AppData (roaming for config/DB, local for models/logs/cache). Install directory is read-only at runtime.
9. **No models are bundled**: the installer ships no speech, voice or LLM weights. Onboarding and the Speech Models page show each model's size and compatibility with this PC; choosing Download fetches only that model's pinned files (SHA-256 verified) into the managed models directory. This keeps the installer small and lets the app refuse models the PC cannot run.
10. **Per-user NSIS installer only**: `installMode: currentUser`, no MSI. The install directory is under the user's profile, so no admin rights are needed and the app can be updated without elevation.
