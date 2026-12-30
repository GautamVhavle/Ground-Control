<div align="center">

<img src="assets/readme/logo.png" width="112" height="112" alt="Ground Control logo" />

# Ground Control

**Speak. It types. Ask. It answers.**

Private, local-first dictation and voice for Apple silicon Mac.

[![macOS](https://img.shields.io/badge/macOS-12%2B%20Apple%20silicon-111113?style=flat-square&logo=apple&logoColor=white)](https://github.com/GautamVhavle/Ground-Control/releases)
[![Latest release](https://img.shields.io/github/v/release/GautamVhavle/Ground-Control?style=flat-square&label=release)](https://github.com/GautamVhavle/Ground-Control/releases/latest)
[![CI](https://github.com/GautamVhavle/Ground-Control/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/GautamVhavle/Ground-Control/actions/workflows/ci.yml)
[![MIT License](https://img.shields.io/badge/license-MIT-2563eb?style=flat-square)](LICENSE)
[![Website](https://img.shields.io/badge/website-GitHub%20Pages-10b981?style=flat-square&logo=github)](https://gautamvhavle.github.io/Ground-Control/)

[**Download for Mac**](https://github.com/GautamVhavle/Ground-Control/releases/latest) ·
[Website](https://gautamvhavle.github.io/Ground-Control/) ·
[Features](#features) ·
[Models](#models-and-engines) ·
[Development](#development) ·
[FAQ](#faq)

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/readme/logo.png" />
  <img src="assets/readme/logo-animation.gif" width="180" alt="Ground Control animated logo" />
</picture>

</div>

Ground Control is an open-source, local-first voice layer for macOS. Hold **Option**, speak naturally, and Ground Control pastes clean text into the app where your cursor is. Speech recognition, English dictation, deterministic cleanup, and local tone polish run on your Mac. No account is required.

No window to manage. No account to create. No audio leaves your Mac by default.

<div align="center">
  <img src="assets/readme/ground-control-macos-window.png" width="920" alt="Ground Control 1.3 AI Providers with Apple Foundation Models selected" />
  <p><sub>Ground Control 1.3: choose Apple Foundation Models, a local Qwen model, or a cloud provider in one quiet place.</sub></p>
</div>

> [!IMPORTANT]
> Ground Control 1.3 is available for **macOS 12 or later on Apple silicon**. Windows support is coming soon.
>
> Version 1.2 predates the in-app updater, so installing 1.3 is a one-time manual upgrade. From 1.3 onward, updates download and verify in the background.

## Why Ground Control

- **Fast by default.** Phonon 2.5 English runs through MLX on Apple silicon. The latest installed 1.2 logs show 0.57 to 0.78 second end-to-end dictation on the M1 test Mac, including transcription and clipboard delivery.
- **Private by architecture.** The default speech, cleanup, and tone pipelines run locally. The optional cloud provider only receives text when you explicitly enable and use it.
- **Clean text, immediately.** Default polish removes filler words, fixes spoken self-corrections, restores punctuation, and normalizes times in a few milliseconds.
- **A shortcut that stays out of the way.** Hold Option while speaking. Release to stop. Clicking the floating indicator never opens the dashboard.
- **Paste without losing your clipboard.** Ground Control pastes the result into the active app, then restores the previous clipboard contents.
- **Useful beyond dictation.** Tone rewrites, Ask AI, translation, spoken Voice answers, and searchable local history use one compact interface.
- **Open and extensible.** Bring local models, choose from the recommended speech catalog, or connect a hosted provider with a verified endpoint.
- **Updates without busywork.** Ground Control checks GitHub Releases in the background, downloads and verifies signed updates, then waits for one click on **Restart to update**.
- **Apple Foundation Models built in.** Eligible macOS 26 Macs use Apple's official FoundationModels framework for private, zero-download Local Polish. Qwen2.5 remains available when you want the fastest measured rewrite engine.

## Updates that stay out of the way

Ground Control uses the same calm update pattern as a modern desktop editor.

1. Four seconds after launch, and every six hours after that, the app checks the latest signed GitHub Release.
2. A newer version downloads in the background with progress in a compact floating card that never shifts the page layout.
3. The archive must pass minisign verification, a strict version comparison, a SHA-256 recheck, and a compatibility check before it can be installed.
4. Click **Restart to update** when you are ready. Ground Control snapshots its database and imported-model manifest, stops its workers, replaces only the app bundle, and relaunches.
5. Settings, history, custom transformations, provider keys, downloaded models, microphone choices, and macOS permissions remain in their existing data directories.

Manual checks live in **Settings → Software update**. Network failures stay quiet during automatic checks and become a clear retry action when you ask for a check yourself.

The public v1.3 build uses a stable ad-hoc signature so macOS accessibility and microphone grants survive rebuilds. A Developer ID signed and notarized build is the next distribution milestone.

## Features

| Feature | What it does |
| --- | --- |
| **Hold Option dictation** | A global press-and-hold shortcut that works in native and web apps. |
| **Phonon 2.5 English** | The default English speech model, running through MLX on Apple silicon. |
| **Local Polish** | Deterministic cleanup plus Apple Foundation Models or fast MLX tone rewrites, with a warm fallback path. |
| **Transformations** | Default, Professional, Friendly, Casual, Technical, translation, Ask AI, Voice Agent, and custom modes. |
| **Voice Agent** | Ask a question out loud and hear a local Kokoro voice answer stream back. |
| **Flexible AI providers** | OpenCode Go, OpenAI, Anthropic, Gemini, xAI, Groq, Mistral, DeepSeek, OpenRouter, Together, Azure OpenAI, Ollama, LM Studio, and llama.cpp. |
| **Model engines** | Import validated Phonon, Whisper, Local Polish, llama.cpp GGUF, and Kokoro voice models without copying large files. |
| **Native macOS glass** | A dark, translucent Tauri interface with SF typography, native traffic lights, and a monochrome template menu bar mark. |
| **Local history** | Searchable SQLite history stored on your Mac. No telemetry and no analytics. |
| **Quiet floating indicator** | A compact five-bar control that stays still at idle and reacts only to live voice levels. |
| **Verified background updates** | Signed GitHub Releases, automatic download, pre-update backup, and a one-click restart flow. |
| **Apple Foundation Models** | Native on-device polish for eligible Macs, selected inside AI Providers with no model download. |

## Download

[**Get the latest macOS release**](https://github.com/GautamVhavle/Ground-Control/releases/latest)

1. Download the DMG from GitHub Releases.
2. Drag **Ground Control** into Applications.
3. Open the app and allow Microphone and Accessibility access.
4. Ground Control downloads Phonon 2.5 English on demand, verifies its checksum, and loads it locally.

Screen Recording is optional and only used when you explicitly attach a screenshot to Ask AI or Voice.

> [!NOTE]
> The current public build is ad-hoc signed and macOS may ask you to confirm the first launch. Release archives are minisign signed for in-app updates. Developer ID signing and notarization are tracked in the roadmap.

## Models and engines

Ground Control ships without multi-hundred-megabyte model weights. Models are downloaded from pinned upstream links, checked, and stored under `~/Library/Caches/Ground Control/models/`.

| Category | Recommended models | Runtime |
| --- | --- | --- |
| English dictation | **Phonon 2.5 English**, Phonon-2 | MLX on Apple silicon, CPU fallback elsewhere |
| Multilingual dictation | Whisper Small, Base, Tiny | faster-whisper and CTranslate2 |
| Tone and grammar polish | **Apple Foundation Models**, Qwen2.5 0.5B Instruct 4-bit, Qwen2.5 1.5B Instruct 4-bit | Native FoundationModels helper on eligible macOS 26 Macs, MLX in the Phonon worker |
| Spoken answers | Kokoro-82M and its 41-voice pack | ONNX in an isolated voice worker |
| General local AI | Any compatible GGUF model | llama.cpp |

### Import your own models

The Models screen shows every engine available in this installation. Imports are validated before they are registered:

- **Phonon:** directory containing `config.json`, `model.fermion`, and `packed_manifest.json`.
- **Whisper:** CTranslate2 directory containing `model.bin` and `config.json`.
- **Local Polish:** MLX directory containing `config.json` and safetensors weights.
- **llama.cpp:** a valid `.gguf` file.
- **Voice:** directory containing `model_q8f16.onnx` and `voices-v1.0.bin`.

Imported models are linked in place and recorded in a persistent manifest. Removing an imported registration does not delete your original files.

## AI providers

AI features are optional. Dictation and Default cleanup work without an API key or provider.

| Provider type | Integrations |
| --- | --- |
| Subscription | **OpenCode Go** with live Go model discovery, session routing headers, and the official endpoint |
| Native cloud API | OpenAI, Anthropic, Google Gemini, xAI, Groq, Mistral, DeepSeek, OpenRouter, Together, Azure OpenAI |
| Local server | Ollama, LM Studio, llama.cpp |
| Local GGUF | Import a model from the Models screen and select it in AI Provider |

Provider cards use official or community-maintained logos and documented base URLs. API keys stay masked and are stored locally in the settings database.

OpenCode Go uses:

```text
Base URL: https://opencode.ai/inference/go/openai/v1
Models:   https://opencode.ai/inference/go/v1/models
```

## Performance

Measured on an 8 GB Apple M1 test Mac with the installed `.app`. No audio is played during tests. Results vary with the Mac, microphone, utterance, and selected polish engine.

| Path | Result |
| --- | ---: |
| Steady cold launch to backend health | under 1 second |
| First Tauri WebSocket after launch | about 2.2 seconds |
| Phonon 2.5 background load | about 3.5 to 4.0 seconds |
| Installed dictation, first run | 255 ms |
| Installed dictation, warm | 167 ms |
| Default deterministic polish | 1 to 2 ms |
| Full auto-paste into TextEdit | 582 to 810 ms including STT and paste |
| Qwen2.5 0.5B tone rewrites, warm | 191 to 624 ms |
| Qwen2.5 0.5B polish benchmark | 115.9 ms median, 193.1 ms p95 |
| Apple Foundation Models polish benchmark | 516.6 ms median, 594.5 ms p95 |

Performance depends on the Mac, microphone, utterance length, and selected tone mode. Default dictation is optimized for the shortest path.

Apple Foundation Models is the preferred default on eligible Macs because it requires no download and corrects intentional grammar errors, spelling mistakes, and spoken self-corrections on-device. In the five-case benchmark it handled one spoken self-correction better than Qwen, but it was 4.5 times slower and changed speaker intent in two cases. Read the [full comparison and recommendation](docs/reports/apple-foundation-models-vs-qwen.md). Choose Qwen when minimum latency matters most.

## Architecture

```mermaid
flowchart LR
    Mic[Microphone or global hotkey] --> UI[Tauri and React]
    UI --> API[FastAPI sidecar]
    API --> STT[Phonon worker]
    STT --> Polish[Deterministic polish or MLX tone model]
    Polish --> Paste[Clipboard and Tauri native paste]
    Updates[Signed GitHub Release checks] --> UI
    API --> Voice[Kokoro voice worker]
    API --> Providers[Optional AI provider]
    API --> DB[(Local SQLite history)]
```

The main Python sidecar never imports Torch or GPL voice dependencies. Phonon and voice inference run in separate frozen workers. This keeps the main process small, isolates native runtimes, and lets a crashed worker restart without taking down the app.

Auto-paste is deliberately split across processes. The sidecar puts the finished text on NSPasteboard and owns clipboard restoration. The main Rust app, which holds the macOS Accessibility grant, sends Command+V. The floating equalizer receives live VAD levels at 20 Hz and renders five compositor-only HTML bars that remain completely still while idle.

| Layer | Technology |
| --- | --- |
| Desktop shell | Tauri 2 and Rust |
| Interface | React 19, TypeScript, Tailwind CSS, Framer Motion |
| Backend | Python 3.12, FastAPI, Pydantic |
| Speech | Phonon 2.5 with Fermion and MLX, faster-whisper, Silero VAD |
| Local AI | MLX through the Phonon worker, llama.cpp |
| Voice | Kokoro-82M, ONNX Runtime, isolated worker |
| Storage | SQLite |
| Packaging | PyInstaller workers, Tauri app and DMG |

## Privacy by architecture

Ground Control has no account system, no telemetry, and no analytics SDK.

- Microphone audio is transcribed and polished on-device by default.
- Settings, transcripts, custom modes, and imported-model registrations live under `~/Library/Application Support/Ground Control`.
- Downloaded models live under `~/Library/Caches/Ground Control/models` and are checked against pinned SHA-256 digests.
- Network access is used only for update checks, model downloads you request, and cloud AI providers you explicitly configure.
- Clipboard restoration keeps the previous clipboard contents local and restores them after paste.

## Development

Requirements: macOS, Xcode Command Line Tools, Rust, Node.js 22+, pnpm 9+, Python 3.12, uv, and FFmpeg for brand builds.

```bash
git clone https://github.com/GautamVhavle/Ground-Control.git
cd Ground-Control

pnpm install
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e "backend[all,dev,packaging]"

# Optional isolated Phonon worker environment
bash scripts/macos/setup-phonon-dev.sh

# Run the desktop app in development
bash scripts/macos/dev.sh
```

### Build the macOS app

```bash
bash scripts/macos/build-workers.sh --clean
bash scripts/macos/build-sidecar.sh --clean
bash scripts/macos/build-apple-polish.sh
bash scripts/macos/build-app.sh --skip-prepare
```

Build products are written under `apps/desktop/src-tauri/target/aarch64-apple-darwin/release/bundle/`.

### Verify changes quickly

```bash
# Isolated scopes
bash scripts/macos/dev-check.sh corrections
bash scripts/macos/dev-check.sh clipboard
bash scripts/macos/dev-check.sh vad
bash scripts/macos/dev-check.sh overlay-ui
bash scripts/macos/dev-check.sh hotkeys
bash scripts/macos/dev-check.sh perf

# Full suites
.venv/bin/python -m pytest backend/tests/unit -q
pnpm --filter @ground-control/desktop typecheck
pnpm --filter @ground-control/desktop test -- --run
cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml
pnpm --dir landing-page build
```

## Project structure

```text
apps/desktop/             Tauri shell, React interface, sidecar resources
backend/groundcontrol/    FastAPI service, pipeline, models, providers
backend/*_worker/         Isolated Phonon and Voice inference workers
assets/brand/             VectorCraft and Rive identity sources
assets/readme/            README assets
docs/                     Architecture, macOS build and research notes
landing-page/             Marketing site deployed to GitHub Pages
scripts/macos/            Build, packaging and isolated test automation
```

## Roadmap

- [x] Local-first Phonon 2.5 dictation on Apple silicon
- [x] Hold Option shortcut and auto-paste with clipboard restore
- [x] Deterministic polish and on-device tone models
- [x] Ask AI, Voice Agent, translation, and local history
- [x] Model engines, local model import, and provider catalog
- [x] Native macOS app, DMG, custom brand, and GitHub Pages site
- [ ] Signed and notarized public release pipeline
- [ ] Windows support, planned after the macOS release matures
- [ ] Community plugin API

## FAQ

<details>
<summary><b>Is Windows available?</b></summary>
<br />
Not yet. Ground Control currently targets macOS 12 or later on Apple silicon. Windows support is coming soon.
</details>

<details>
<summary><b>Does Ground Control work offline?</b></summary>
<br />
Yes. Phonon dictation, Default cleanup, local models, history, and Kokoro speech can run offline. A hosted AI provider is only contacted when you configure and use it.
</details>

<details>
<summary><b>Which shortcut starts dictation?</b></summary>
<br />
Press and hold Option. Release when you finish speaking. The shortcut can be changed in Settings.
</details>

<details>
<summary><b>Why does Ground Control ask for Accessibility access?</b></summary>
<br />
macOS requires Accessibility for global key monitoring and for posting the paste keystroke into another app.
</details>

<details>
<summary><b>Can I use my own local model?</b></summary>
<br />
Yes. Import a supported Phonon, Whisper, Local Polish, GGUF, or Kokoro model from the Models screen. The app validates the format before registering it.
</details>

<details>
<summary><b>Is there a small built-in correction model?</b></summary>
<br />
Yes. Eligible Macs running macOS 26 use Apple Foundation Models for private, zero-download corrections. Qwen2.5 MLX is also available as the faster measured option. Both engines are selected in AI Providers and stay separate from cloud providers.
</details>

<details>
<summary><b>Does Ground Control use Siri as its language model?</b></summary>
<br />
No. Siri does not expose a public general-purpose chat model API. Ground Control uses Apple's FoundationModels framework directly on eligible macOS 26 Macs. App Intents let Siri invoke actions an app exposes, which is a separate integration path.
</details>

<details>
<summary><b>How do updates work?</b></summary>
<br />
Ground Control checks the latest GitHub Release in the background, downloads and verifies signed updates, and shows a **Restart to update** button when the archive is ready. User settings, history, and downloaded models are outside the app bundle, and a pre-update snapshot is created before installation.
</details>

## Contributing

Issues and focused pull requests are welcome. Read [CONTRIBUTING](docs/CONTRIBUTING.md), [DEVELOPMENT](docs/DEVELOPMENT.md), and [SECURITY](SECURITY.md) before changing core runtime or packaging code.

Every pull request runs the landing checks on Linux and the complete macOS app and backend verification in parallel. For a faster local loop, start with one isolated scope from [Verify changes quickly](#verify-changes-quickly) and run the full suites before opening a pull request.

<div align="center">

**If Ground Control makes your Mac feel faster, star the repository and share it with someone who types too much.**

[Website](https://gautamvhavle.github.io/Ground-Control/) · [Releases](https://github.com/GautamVhavle/Ground-Control/releases) · [Issues](https://github.com/GautamVhavle/Ground-Control/issues)

</div>
