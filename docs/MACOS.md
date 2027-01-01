# Ground Control on macOS

Ground Control runs natively on **Apple Silicon Macs** (macOS 12 Monterey or newer). This guide covers
installing the app, macOS permissions, data locations, development, packaging and release.

---

## Install (Apple Silicon)

1. In **Assets** on the [latest release](https://github.com/GautamVhavle/Ground-Control/releases/latest),
   download `GROUNDCONTROL_<version>_aarch64.dmg`. The `.tar.gz` and `.sig` files are for the updater.
2. Open the DMG and drag **Ground Control** into **Applications**.
3. Launch Ground Control from Applications.
4. Choose your microphone. Allow **Microphone** for recording and **Accessibility** for the shortcut
   and paste. You can leave **Screen Recording** off for dictation. Review access under
   **Settings → macOS Permissions**.
5. Download the suggested **Phonon 2.5 English** speech model, or choose a compatible alternative.
   Wait for verification, test your microphone and finish setup. You can add other models later.

Local development builds are ad-hoc signed, so the first launch may need **System Settings →
Privacy & Security → Open Anyway**. Release builds signed with a Developer ID and notarized open
without warnings.

Intel Macs are not supported in this release: the Python stack (Phonon-2 / `fermion-research`)
pins `numpy<2` on x86_64 macOS, which conflicts with the rest of the dependency set.

### Try your first sentence

Open TextEdit and click in a blank document. Hold <kbd>Option</kbd>, say “The next review is on
Friday” and let go. With auto-paste on, the transcript appears at the cursor. If you see it only on
the Dashboard, use **Copy**, then check Accessibility and the auto-paste setting. If the meter never
moves, check your microphone selection and [permissions](#permissions).

### Choose what happens next

| Goal | In Ground Control |
| --- | --- |
| Change the shortcut | Open **Settings → Dictation shortcuts** and change **Record hotkey**. |
| Write in a different tone | Set up a local polish model in **AI Providers**, then select a tone under **Transformations**. Try [a custom mode](../README.md#custom-transformations) for a repeated format. |
| Dictate in another language | Choose a compact TinyASR pack for CPU-only recognition or a multilingual Whisper model in **Models**. To change the output language too, configure an AI provider and choose a target under **Translation**. |
| Ask about a document | Configure an AI provider, activate **Ask AI**, copy a short passage and hold your dictation shortcut to ask a question. The answer goes into the active text field. Switch back to dictation when finished. |
| Hear a reply | Configure an AI provider and download the Kokoro voice pack in **Models**. Hold <kbd>Option</kbd> + <kbd>Space</kbd> to ask. Change the voice, speed or answer length in **Voice Agent** settings. |
| Recover a previous dictation | Open **History**, search for a word in a past dictation, then copy or favorite the result. |

> [!IMPORTANT]
> **Check the clipboard before asking a question.** Voice Agent includes clipboard context by default.
> In its settings, open **Memory & context** and turn off **Use copied text, screenshots and documents**
> to opt out. If you choose a cloud provider, it can receive your question, included conversation turns
> and attached context. A screenshot requires a model with image support. See [Privacy](../README.md#privacy).

---

## Permissions

| Permission | Why | Where |
| --- | --- | --- |
| **Accessibility** | Hold-to-talk Option listener, hotkey capture and pasting text with Cmd+V | System Settings → Privacy & Security → Accessibility |
| **Microphone** | Recording for dictation and the Voice Agent | **Grant…** in Settings → macOS Permissions (system Allow / Don't Allow alert), or automatically on the first recording; System Settings → Privacy & Security → Microphone |
| **Screen Recording** | Optional, for screenshot context | System Settings → Privacy & Security → Screen Recording |

- When running in development (`bash scripts/macos/dev.sh`), grant these permissions to the
  **terminal app** that launched Tauri (Terminal, iTerm, VS Code) rather than to Ground Control.
- **Settings → macOS Permissions** reports the app’s Microphone, Accessibility and
  optional Screen Recording grants. Input Monitoring is not required: the Option listener is an
  Accessibility-authorized pass-through event filter that returns `Keep` for every event.
  Ground Control deliberately does **not** probe Automation/AppleEvents from the sidecar: calling
  `AEDeterminePermissionToAutomateTarget` off the main thread crashed Settings on macOS 26.
  Paste uses CGEvents through `pynput`; the `osascript` fallback is only attempted if that fails
  and may show its own system prompt at that point.
- Use **Grant…** to request access. If you previously denied microphone access, use **Settings**
  to enable it in Privacy & Security. Ground Control checks again when you return to the app.
  **Recheck** runs the same checks manually.
- The sidecar reports its own grants and shortcut listener health through
  `GET /api/system/permissions`. Ground Control retries a stopped listener when Accessibility is
  granted. If the sidecar still needs the new grants, select **Restart**.
- **Rebuilds keep permissions.** macOS pins each TCC grant to the app's designated code
  requirement. A plain ad-hoc signature uses the binary's cdhash as requirement, which changes
  on every rebuild, so the old grant stops matching (System Settings can still show the toggle
  on while the new build is untrusted). `scripts/macos/build-app.sh` therefore ad-hoc signs
  local builds with an **identifier-only designated requirement** (`designated => identifier
  "com.groundcontrol.app"`, and `.backend` / `.phonon-worker` / `.voice-worker` for the nested
  binaries), which stays valid across rebuilds - grant once, keep it. Developer ID builds keep
  the normal certificate-based requirements.

---

## Default hotkey

The macOS default is **hold bare Option**. Pressing and holding either Option key starts a short
28 ms disambiguation window, then captures from the microphone; releasing stops and transcribes.
A quick tap or Option+letter symbol does not record. The listener is global, passive with respect
to normal typing and copy/paste, and works while another app is focused. The Windows default
remains Ctrl+Space. Change either in **Settings → Dictation shortcuts → Record hotkey**.

The floating five-bar control is a non-activating overlay. It accepts the first mouse press
without stealing keyboard focus, ignores transparent margins, opens the app on a click, opens
the transformation menu on right-click, and follows the pointer 1:1 when dragged. Its position is
stored by the macOS window session; use **Reopen Overlay** in Settings to restore the default spot.

---

## Data locations

| Data | Location |
| --- | --- |
| Settings, database, history | `~/Library/Application Support/Ground Control/` |
| Cache (temporary files, downloads) | `~/Library/Caches/Ground Control/` |
| Logs | `~/Library/Logs/Ground Control/` |
| Start on login | `~/Library/LaunchAgents/com.groundcontrol.app.plist` (label `com.groundcontrol.app`) |
| Downloaded models | `~/Library/Caches/Ground Control/models/speech/` (on demand; no models inside the `.app`). Local Polish downloads live in `.../correction-qwen2.5-1.5b/` and `.../correction-qwen2.5-0.5b/`. |
| Workers (inside the app) | `Ground Control.app/Contents/Resources/voice-worker`, `.../phonon-worker`, `.../tinyasr-worker` |

Environment overrides `GROUNDCONTROL_LOCAL_APPDATA_DIR` and `GROUNDCONTROL_ROAMING_APPDATA_DIR` work on
macOS exactly as on Windows. Development keeps the `<repo>/cache`, `<repo>/config` and
`<repo>/logs` directories.

---

## Development setup

Prerequisites: Xcode Command Line Tools (`xcode-select --install`), Homebrew, Node 22.22.2+ on the 22.x line, pnpm 9,
[uv](https://docs.astral.sh/uv/), Rust stable (rustup), Git LFS.

```bash
bash scripts/macos/check-toolchain.sh

git lfs install
pnpm install

uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e "backend[all,dev,packaging]"

# Phonon worker venv (optional; otherwise Phonon 2.5 is marked unavailable and Whisper works)
bash scripts/macos/setup-phonon-dev.sh      # creates .venv-phonon (torch + Fermion + MLX runtime)

# Backend + Tauri dev loop
bash scripts/macos/dev.sh
# or run the two processes manually:
.venv/bin/python -m groundcontrol
pnpm --filter @ground-control/desktop tauri dev
```

`scripts/macos/dev.sh` starts the backend from `.venv`, waits for
`http://127.0.0.1:8741/api/health`, then launches `tauri dev`. Use `--backend-only` or
`--tauri-only` to run one half.

### What runs on Apple Silicon

| Component | Status on macOS |
| --- | --- |
| faster-whisper / CTranslate2 (Whisper tiny, base, small) | Supported, CPU `int8` (models downloaded on demand into `~/Library/Caches/Ground Control/models/speech/`) |
| Telegram TinyASR | Supported in the isolated `tinyasr-worker`; Apache-2.0 Rust SIMD runtime on CPU only. All 37 official packs download on demand with pinned SHA-256 checks and unpack temporarily during load |
| Silero VAD (ONNX) | Supported through `onnxruntime` |
| Kokoro-82M TTS (Voice worker) | Supported; `espeakng-loader` ships `libespeak-ng.dylib` in the wheel |
| Phonon 2.5 English / Phonon-2 worker (`fermion-research` + MLX) | Supported in the isolated `.venv-phonon`; Apple Silicon uses Metal through MLX, with the CPU engine as fallback |
| LLM (llama.cpp / Ollama / LM Studio / OpenAI-compatible) | Supported through HTTP providers; `llama-cpp-python` builds from source |
| Local Polish (Qwen2.5 1.5B recommended / 0.5B light MLX) | Runs inside the existing Phonon MLX worker. Default and every tone transformation use the selected real LLM. Qwen 1.5B takes roughly 0.2 to 0.35 s warm on M1 for cleanup; tone modes add a second model-backed pass for the selected style. Shared prompt-prefix caches avoid repeated instruction prefill. Models download on demand from pinned official snapshots |
| CUDA / NVIDIA | Not applicable; the UI reports `cuda_available: false` and CPU is used |

Notes:

- Whisper is CPU-only on macOS (`ctranslate2.get_cuda_device_count()` is 0). CTranslate2 may log a
  tip about its experimental MPS backend; Ground Control keeps the stable CPU path.
- TinyASR uses the pinned `dkaraush/tinyasr` runtime and never runs on Metal or CUDA. A pack folder
  contains one `.tzf` or `.tzf.gz` speech pack, `silero_vad.onnx` or `.gz`, and optional `tinylid`
  language detection and `tinypar` paragraph helpers. The installer ships the worker only, never
  TinyASR speech packs or helper weights.
- `ground-control-phonon-worker.spec` keeps `torch/bin/torch_shm_manager` (torch locates it at import
  time), keeps `sympy`/`networkx`/`jinja2` (imported by torch.fx / torch.distributed), drops
  fermion's Linux/Windows kernel libraries, and copies every SHA-256-pinned fermion kernel
  byte-for-byte (PyInstaller rewrites Mach-O headers and would break fermion's pins). The build
  fails loudly if a pinned kernel's hash changes.
- The Phonon worker defaults to Fermion's **MLX** engine on Apple Silicon. `setup-phonon-dev.sh`
  installs `mlx`, `mlx-audio`, `mlx-lm`, `soundfile`, `scipy` and `zstandard`; the worker launches
  with `FERMION_DEVICE=mlx`. Fermion's experimental `tdt16` decoder is disabled with the
  pinned MLX 0.33 runtime because its stacked control tensors have mismatched shapes; the stock
  graph decoder is still about 0.2 s for a short warm dictation.
- The worker's packed-container adapter decodes independent five-value records concurrently. This
  cuts model load time by roughly half while preserving the exact packed format and weights.
- `scripts/macos/build-app.sh` restores PyInstaller's `libmlx.dylib` / `libjaccl.dylib` symlinks
  after Tauri copies resources. Without them, `mlx.metallib` is not beside the resolved dylib and
  MLX traps while creating its Metal device.
- Audio devices enumerate through **Core Audio** (`_MACOS_PREFERRED_HOST_API`); the default input
  and output devices work without configuration.

---

## Building the app

```bash
bash scripts/macos/build-sidecar.sh   # PyInstaller sidecar + _internal (no models bundled)
bash scripts/macos/build-workers.sh   # Frozen voice, phonon and TinyASR workers (+ smoke tests)
bash scripts/macos/build-app.sh       # Tauri .app + .dmg (runs the above if missing)
```

| Output | Path |
| --- | --- |
| Sidecar binary | `apps/desktop/src-tauri/binaries/ground-control-backend-aarch64-apple-darwin` |
| Sidecar runtime | `apps/desktop/src-tauri/_internal/` (no models bundled) |
| Voice worker | `apps/desktop/src-tauri/voice-worker/` (includes `GPL-3.0.txt`, `NOTICE.txt`, `SOURCE-OFFER.txt`) |
| Phonon worker | `apps/desktop/src-tauri/phonon-worker/` |
| TinyASR worker | `apps/desktop/src-tauri/tinyasr-worker/` (Rust library, license and Python worker, no packs) |
| App bundle | `apps/desktop/src-tauri/target/aarch64-apple-darwin/release/bundle/macos/Ground Control.app` |
| DMG | `apps/desktop/src-tauri/target/aarch64-apple-darwin/release/bundle/dmg/GROUNDCONTROL_<version>_aarch64.dmg` |
| Updater archive | `.../bundle/macos/Ground Control.app.tar.gz` (+ `.sig` when updater signing is configured) |

How the bundle is laid out: Tauri's `tauri.macos.conf.json` copies `_internal/` into
`Contents/Resources/_internal` (through `bundle.macOS.files`) and the workers plus
`THIRD_PARTY_NOTICES.txt` into `Contents/Resources/`. `build-app.sh` then adds a
`Contents/Frameworks -> Resources/_internal` symlink because PyInstaller's macOS bootloader
looks for `libpython*.dylib` under `Contents/Frameworks` when the executable is inside an
`.app`, then signs the bundle. Keeping the payload under `Resources` makes codesign treat it
as sealed data instead of code; `groundcontrol/system/paths.py` searches `_MEIPASS`, the
executable directory, `Contents/MacOS/_internal`, `Contents/Resources` and
`Contents/Resources/_internal`, so workers resolve. The sidecar executable
lives in `Contents/MacOS/ground-control-backend` (Tauri renames the
`ground-control-backend-aarch64-apple-darwin` sidecar input).

All Mach-O binaries are ad-hoc signed (`codesign --force --sign -`) so Apple Silicon can execute
them. `scripts/macos/build-app.sh` verifies the signature and prints the DMG path.

### `tauri.macos.conf.json`

| Setting | Purpose |
| --- | --- |
| `bundle.targets: ["app"]` | Tauri builds the `.app`; `build-app.sh` post-processes, signs it and creates the DMG with `hdiutil` (Windows keeps `msi` from `tauri.conf.json`) |
| `bundle.macOS.minimumSystemVersion: "12.0"` | Minimum supported macOS |
| `bundle.macOS.entitlements: "entitlements.plist"` | Audio input, Apple Events, JIT, unsigned executable memory, library validation exemption |
| `bundle.macOS.hardenedRuntime: false` | Off for local ad-hoc builds; turn on with a Developer ID (see below) |
| Main window `titleBarStyle: "Overlay"`, `hiddenTitle`, `trafficLightPosition` | Native traffic lights inset over the sidebar; no custom Windows buttons |
| Overlay window `visibleOnAllWorkspaces`, `focus: false` | Floating indicator follows every Space without stealing focus |
| `bundle.macOS.files` | Copies `_internal` into `Contents/Resources/_internal` |

`Info.plist` (same folder as `tauri.conf.json`) adds `NSMicrophoneUsageDescription`,
`NSAppleEventsUsageDescription` and the copyright string. `app.macOSPrivateApi: true` in
`tauri.conf.json` is required for the transparent overlay window.

### Runtime shell behaviour on macOS

- The standard macOS application menu (About, Edit, Window, Quit with Cmd+C/V/X/A) is installed so
  text fields work with the usual shortcuts.
- Closing the main window hides it; the app keeps running in the menu bar. Clicking the Dock icon
  reopens it (`RunEvent::Reopen`).
- Left-clicking the menu-bar icon shows the main window; right-click opens the menu (Show Window,
  LLM Post-processing, Start/Stop Recording, Settings, Quit Ground Control).
- Quitting stops the sidecar and its descendants via `pgrep -P` + `SIGTERM` (up to 2.5 s grace)
  before the process is killed, so no Phonon or Voice worker survives the app and the instance
  lock is released. If the shell dies unexpectedly (crash, `SIGKILL`), the sidecar's parent
  watchdog notices it was reparented and shuts itself down the same way.
- The production shell spawns the backend process directly before Tauri builds its webviews, so
  Python startup and WKWebView construction overlap. On the local M1 build, `/api/health` is ready
  in about 1 s and the first WebSocket connects in about 2.2 s.
- The frozen sidecar disables loguru's `enqueue=True` and pre-seeds `tqdm`'s multiprocessing
  lock on POSIX. Both would otherwise spawn a `multiprocessing` resource tracker through
  `sys.executable` - the sidecar binary itself - and start a second backend. The frozen
  sidecar catches uvicorn's post-shutdown signal re-raise so cleanup (lock removal, logger
  flush) always runs.
- The App Nap / hardened runtime note: local ad-hoc builds do not enable hardened runtime; release
  builds with a Developer ID should enable it and keep the entitlements above.

---

## Signing and notarization (release)

1. Obtain an Apple **Developer ID Application** certificate and install it in the login keychain.
2. Set the signing identity for Tauri, e.g. `APPLE_SIGNING_IDENTITY=Developer ID Application: Name (TEAMID)`
   and enable hardened runtime in `tauri.macos.conf.json` (`"hardenedRuntime": true`).
3. Build with `bash scripts/macos/build-app.sh`; Tauri signs the `.app` with the entitlements in
   `entitlements.plist`. PyInstaller's Mach-O files are ad-hoc signed by the build scripts; Tauri
   re-signs the bundle deeply during bundling.
4. Notarize:

   ```bash
   xcrun notarytool submit Ground Control.app.tar.gz --keychain-profile groundcontrol --wait
   xcrun stapler staple Ground Control.app
   xcrun stapler staple GROUNDCONTROL_<version>_aarch64.dmg
   ```

5. Verify: `spctl --assess --type execute Ground Control.app` and `codesign --verify --deep --strict Ground Control.app`.

Updater artifacts: `scripts/macos/build-app.sh` writes `Ground Control.app.tar.gz` and signs it
(`.sig`) when `TAURI_SIGNING_PRIVATE_KEY` is set. Add a `darwin-aarch64` entry to `latest.json`
next to the Windows `windows-x86_64-msi` one:

```json
{
  "version": "1.2.0",
  "notes": "…",
  "pub_date": "2026-12-22T00:00:00Z",
  "platforms": {
    "darwin-aarch64": {
      "signature": "<contents of Ground Control.app.tar.gz.sig>",
      "url": "https://github.com/GautamVhavle/Ground-Control/releases/download/v1.2.0/Ground Control.app.tar.gz"
    },
    "windows-x86_64-msi": {
      "signature": "<contents of the .msi.sig>",
      "url": "https://github.com/GautamVhavle/Ground-Control/releases/download/v1.2.0/GROUNDCONTROL_1.2.0_x64_en-US.msi"
    }
  }
}
```

See [CODE_SIGNING.md](CODE_SIGNING.md) for the existing Windows flow and key handling.

---

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| Hotkey does nothing; paste does not fire | Click **Grant…** for Accessibility. It clears any stale TCC record for the bundle and prompts the current build; switch Ground Control on in System Settings, then click **Recheck** |
| Ground Control is not listed under Screen Recording | It is added the first time the app requests it: click **Grant…** next to Screen Recording, then toggle Ground Control on in the System Settings pane that opens |
| Permission card still shows "Not granted" after toggling | Click **Grant…** once to refresh the stale entry, then enable Ground Control again. If the app process already saw `true`, click **Recheck**; restart only if the sidecar must re-read its process-local cache |
| "Failed to connect to http://127.0.0.1:8741/..." or "No speech models found" in the app | Either the backend is still starting (wait 2–3 s) or CORS is rejecting the WebView origin. macOS Tauri 2 serves the UI from `tauri://localhost`; it must be in `Settings.allowed_origins` (see `docs/DISTRIBUTION.md` §4). If you see this after pulling backend changes, rebuild the sidecar/app |
| Recording produces silence | Grant **Microphone** permission; check the device in **Settings → Audio** |
| "Ground Control is damaged" or Gatekeeper blocks a local build | Ad-hoc builds: right-click → Open, or `xattr -dr com.apple.quarantine Ground Control.app` |
| `Phonon 2.5 English` falls back to Whisper Small | Check that the default speech model is downloaded in **Models**. For development builds, check `.venv-phonon` and run `bash scripts/macos/setup-phonon-dev.sh` if missing. |
| Voice Agent is silent | Check that an AI provider is ready and Kokoro is downloaded in **Models**. Check the output device and the Voice worker log in `~/Library/Logs/Ground Control/`. |
| `scripts/macos/check-toolchain.sh` fails | Install the missing tool it prints (Xcode CLT, rustup, `brew install uv`, `npm install -g pnpm`) |
| Backend does not start in dev | Run `.venv/bin/python -m groundcontrol` manually and read the traceback; ensure `.venv` was created with `uv venv .venv --python 3.12` |
| LaunchAgent not created by "Start on login" | Check `~/Library/LaunchAgents/com.groundcontrol.app.plist`; in development the LaunchAgent is skipped (start-on-login only applies to installed `.app` bundles) |
| App icon shows a generic icon | Rebuild with `scripts/macos/build-app.sh` (uses `icons/icon.icns` generated by the VectorCraft and Rive brand pipeline in `assets/brand/`) |

Logs: `~/Library/Logs/Ground Control/`. Crash reports and backend stderr are also visible when running
`.venv/bin/python -m groundcontrol`.

---

## Automation / CI

`.github/workflows/ci.yml` includes:

- **backend-macos** - `macos-14`, Python 3.12, `ruff`, `ruff format --check`, `pyright`, unit tests.
- **desktop-macos** - frontend typecheck/lint/test/build and `cargo test` for the Tauri shell.

Windows jobs (`backend` on `windows-latest`, `desktop` on `ubuntu-latest`) remain unchanged.
