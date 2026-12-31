<div align="center">
  <img src="assets/readme/hero.png" width="1200" alt="Ground Control: local-first voice for Mac" />
</div>

<div align="center">

[![macOS 12+ Apple silicon](https://img.shields.io/badge/macOS-12%2B%20Apple%20silicon-111113?style=for-the-badge&logo=apple&logoColor=white)](https://github.com/GautamVhavle/Ground-Control/releases)
[![Latest release](https://img.shields.io/github/v/release/GautamVhavle/Ground-Control?style=for-the-badge&label=release)](https://github.com/GautamVhavle/Ground-Control/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/GautamVhavle/Ground-Control/ci.yml?branch=main&style=for-the-badge&label=ci)](https://github.com/GautamVhavle/Ground-Control/actions/workflows/ci.yml)
[![MIT License](https://img.shields.io/badge/license-MIT-2563eb?style=for-the-badge)](LICENSE)

[![Download for macOS](https://img.shields.io/badge/Download_for_macOS-0A84FF?style=for-the-badge&logo=apple&logoColor=white)](https://github.com/GautamVhavle/Ground-Control/releases/latest)
[![Website](https://img.shields.io/badge/Website-Ground_Control-111113?style=for-the-badge&logo=github&logoColor=white)](https://gautamvhavle.github.io/Ground-Control/)
[![Docs](https://img.shields.io/badge/Docs-Architecture_%26_Guides-111113?style=for-the-badge&logo=readthedocs&logoColor=white)](docs/ARCHITECTURE.md)

</div>

**Hold Option. Speak. Keep working.**

Ground Control is a native macOS voice layer that turns speech into clean, corrected text in any app. Audio, transcription, cleanup, and private polish stay on your Mac by default. No account, no telemetry, and no model weights inside the installer.

<div align="center">
  <img src="assets/readme/ground-control-macos-window.png" width="1080" alt="Ground Control 1.3 AI Providers with Apple Foundation Models selected" />
  <p><sub>Ground Control 1.3: Apple Foundation Models loaded and ready beside local Qwen and cloud providers.</sub></p>
</div>

## Why it feels different

| Private by design                                                                                               | Fast where it counts                                                                                                                          | Native to the Mac                                                                                                           |
| --------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| Audio is processed locally by default. Cloud providers only see text when you explicitly configure and use one. | Phonon 2.5 English, a real on-device editing model, compiled runtimes, and native clipboard delivery are tuned for the release-to-paste path. | Native glass, SF typography, a borderless voice meter, real menu bar behavior, and macOS permissions that survive rebuilds. |

### New in 1.7

- **Fourteen verified transcription models.** Models now covers seven Phonon builds and seven Whisper builds, from the 8.7 MB Phonon Nano to Whisper Large v3. Every download is pinned to an official source, size and SHA-256 digest.
- **Original provider marks.** Phonon cards carry the Fermion Research mark and Whisper cards carry the OpenAI Whisper mark, with a recorded source notice.
- **Fully compatible custom imports.** Phonon 2, 2.5 English, 2.5 Multilingual, Nano and every Phonon-1 layout validate and load from any folder name. CTranslate2 Whisper directories work the same way, all by reference.
- **Verified new runtimes.** Real official Phonon 2.5 Multilingual and Phonon Nano files loaded and transcribed the local fixture through the worker path.

## What is inside

| Capability                    | What it does                                                                                                                                                                                                          |
| ----------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Hold Option dictation**     | A global press-and-hold shortcut. Release to stop, transcribe, correct, paste, and restore your clipboard.                                                                                                            |
| **Phonon 2.5 English**        | The default English speech model on Apple silicon through MLX. No language menu, no cloud request.                                                                                                                    |
| **Model-backed Local Polish** | Default and every tone transformation run through the selected on-device LLM. Qwen2.5 1.5B is recommended for corrections; Qwen2.5 0.5B is the lighter option; Apple Foundation Models is supported on eligible Macs. |
| **Transformations**           | Default, Professional, Friendly, Casual, Technical, translation, custom modes, Ask AI, and Voice Agent.                                                                                                               |
| **Voice Agent**               | Optional spoken answers with Kokoro-82M. The model downloads only if you choose to use it.                                                                                                                            |
| **AI Providers**              | OpenCode Go subscription support plus OpenAI, Anthropic, Gemini, xAI, Groq, Mistral, DeepSeek, OpenRouter, Together, Azure OpenAI, Ollama, LM Studio, and llama.cpp.                                                  |
| **Bring your own engines**    | Import validated Phonon 2, 2.5 English, 2.5 Multilingual, Nano and Phonon-1 folders, Whisper CTranslate2 folders, MLX polish, llama.cpp GGUF, and Kokoro models without copying large files.                          |
| **Verified updates**          | Background GitHub Release checks, signed download, pre-update backup, one-click restart, and preserved settings, history, and models.                                                                                 |
| **24-hour diagnostics**       | Rotating logs are merged into a filterable, searchable view for faster support without sending telemetry anywhere.                                                                                                    |

## From voice to typed text

1. **Press and hold Option.** The borderless five-bar meter becomes active only while you speak. It stays completely still at idle.
2. **Release.** Ground Control stops capture with a bounded close path and transcribes with Phonon 2.5 English. The raw transcript goes directly to the selected on-device LLM for cleanup.
3. **Keep working.** Tone transformations run the same model-backed cleanup first and then apply their selected style. If the model is unavailable or its reply fails validation, the raw transcript is kept instead of applying hidden rewrite rules. The finished text is pasted into the active app with one trailing space and the previous clipboard contents are restored.

The dashboard always tells you which engine is actually ready. You will see **Apple ready**, **Qwen fallback ready**, or a warming state instead of a misleading green light.

## Install

[**Download the latest macOS release**](https://github.com/GautamVhavle/Ground-Control/releases/latest) and drag Ground Control into Applications.

On first launch, onboarding does exactly what you asked it to do:

1. Choose your microphone.
2. Download **Phonon 2.5 English** from its official pinned source. Ground Control verifies the archive and waits until the model is installed before Continue becomes available.
3. Test your voice and finish.

Only that single speech model downloads during onboarding. You can choose another compatible model from the disclosure if you want one. Kokoro voice, Local Polish models, Whisper variants, and llama.cpp models remain optional downloads from **Models** later.

> [!IMPORTANT]
> The installer contains no speech, voice, or polish model weights. It contains the compiled runtimes only. Every model is downloaded on demand and checked against pinned SHA-256 digests.
>
> Version 1.2 predates the in-app updater. Install 1.3 manually once; later releases update in place and keep your data.

## Models and official sources

| Category          | Recommended models                                                                                                                                                                                                                                                                                                                                                                                                                                        | Runtime and source                                                                                                                                                                                                                               |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Phonon dictation  | **Phonon 2.5 English** (default), [Phonon 2.5 Multilingual](https://huggingface.co/FermionResearch/Phonon-2.5), [Phonon-2](https://huggingface.co/FermionResearch/Phonon-2), [Phonon Nano](https://huggingface.co/FermionResearch/Phonon-Nano), [Phonon-1 Micro](https://huggingface.co/FermionResearch/Phonon-1-Micro), [Phonon-1](https://huggingface.co/FermionResearch/Phonon-1), [Phonon-1 Big](https://huggingface.co/FermionResearch/Phonon-1-Big) | Fermion and MLX on Apple silicon. Phonon 2.5 Multilingual supports 25 languages. Phonon Nano is 8.7 MB. Every archive or raw file is checksum-pinned.                                                                                            |
| Whisper dictation | Whisper Tiny, Base, Small, Medium, Distil Large v3, Large v3 Turbo, Large v3                                                                                                                                                                                                                                                                                                                                                                              | faster-whisper and CTranslate2 from pinned [Systran](https://huggingface.co/Systran) and [dropbox-dash](https://huggingface.co/dropbox-dash/faster-whisper-large-v3-turbo) repositories. Large v3 Turbo is the recommended multilingual Whisper. |
| Private polish    | **Apple Foundation Models**, Qwen2.5 1.5B Instruct 4-bit (recommended), Qwen2.5 0.5B Instruct 4-bit (light)                                                                                                                                                                                                                                                                                                                                               | Native FoundationModels helper on eligible macOS 26 Macs, or MLX. [Qwen 1.5B](https://huggingface.co/mlx-community/Qwen2.5-1.5B-Instruct-4bit), [Qwen 0.5B](https://huggingface.co/mlx-community/Qwen2.5-0.5B-Instruct-4bit)                     |
| Spoken answers    | Kokoro-82M and its 41-voice pack                                                                                                                                                                                                                                                                                                                                                                                                                          | ONNX in an isolated optional voice worker. [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M)                                                                                                                                               |
| General local AI  | Any compatible GGUF model                                                                                                                                                                                                                                                                                                                                                                                                                                 | llama.cpp                                                                                                                                                                                                                                        |

Imported models are validated into the right engine: Phonon 2, 2.5 English, 2.5 Multilingual, Nano and Phonon-1 directories, CTranslate2 Whisper directories, MLX polish directories, GGUF files, or Kokoro ONNX directories. Arbitrary custom folder names receive the exact temporary profile alias the runtime needs. Registrations stay local and removing an import never deletes your original file. Phonon and Whisper cards display the original Fermion Research and OpenAI marks; source notes live in `apps/desktop/public/models/NOTICE.txt`.

## Apple Foundation Models and Qwen

Apple Foundation Models uses the official macOS 26 **FoundationModels** framework through `SystemLanguageModel`, `LanguageModelSession`, `GenerationOptions`, and `session.prewarm`. It is not Siri. Siri has no public general chat-model API; App Intents are a separate way for Siri to invoke app actions.

Apple is not automatically better than Qwen. In the controlled five-case benchmark on this 8 GB M1:

- **Qwen2.5 0.5B MLX** averaged **115.9 ms median** and was more faithful to the speaker's wording in most cases.
- **Apple Foundation Models** averaged **516.6 ms median**, corrected the spoken self-correction case better, but changed speaker intent in two cases.
- Under heavy system load, macOS can throttle the Apple model to several seconds. Ground Control therefore keeps warm Qwen ready, reports **Qwen fallback ready**, and never blocks paste on a throttled Apple request.

Read the [full Apple versus Qwen report](docs/reports/apple-foundation-models-vs-qwen.md) for the fixture set, exact outputs, and limitations.

## Performance

Measured on the 8 GB Apple M1 development Mac with the installed app. Results vary by Mac, microphone, utterance, and selected engine.

| Path                                    |                                                   Result |
| --------------------------------------- | -------------------------------------------------------: |
| Steady cold launch to backend health    |                                           under 1 second |
| First Tauri WebSocket after launch      |                                        about 2.2 seconds |
| Phonon 2.5 background load              |                                 about 3.5 to 4.0 seconds |
| Installed dictation, first measured run |                                                   517 ms |
| Installed dictation, warm               |                                            440 to 457 ms |
| Default LLM cleanup, warm               |                                            185 to 350 ms |
| Two-pass tone transformation, warm      |                                            445 to 805 ms |
| Audio capture stop worst-case budget    |                             250 ms before detached abort |
| Auto-paste into TextEdit                | about 850 ms including STT, LLM cleanup and native paste |
| Qwen2.5 0.5B tone rewrites, warm        |                                            191 to 624 ms |
| Qwen2.5 0.5B benchmark                  |                            115.9 ms median, 193.1 ms p95 |
| Apple Foundation Models benchmark       |                            516.6 ms median, 594.5 ms p95 |

## Architecture

```mermaid
flowchart LR
    Mic[Microphone and Option hold] --> API[FastAPI sidecar]
    API --> STT[Phonon 2.5 worker]
    STT --> Clean[Selected LLM cleanup]
    Clean --> Polish[Optional tone transformation]
    Polish --> Paste[Tauri native paste]
    API --> Voice[Optional Kokoro worker]
    API --> Providers[Optional cloud providers]
    API --> DB[(Local SQLite history)]
    Releases[Signed GitHub Releases] --> Updater[Tauri updater]
```

| Layer         | Technology                                               |
| ------------- | -------------------------------------------------------- |
| Desktop shell | Tauri 2 and Rust                                         |
| Interface     | React 19, TypeScript, Tailwind CSS 4, Framer Motion      |
| Backend       | Python 3.12, FastAPI, Pydantic                           |
| Speech        | Phonon 2.5 with MLX and Fermion, faster-whisper fallback |
| Polish        | Apple FoundationModels, MLX, llama.cpp                   |
| Voice         | Kokoro-82M through ONNX Runtime in an isolated worker    |
| Storage       | SQLite                                                   |
| Packaging     | PyInstaller workers, Tauri app and DMG                   |

The Python sidecar never imports Torch or GPL voice dependencies. Speech and voice inference run in isolated workers, native paste runs in the Rust app that owns the Accessibility grant, and the floating meter updates at 20 Hz with compositor-only transforms.

## Privacy

Ground Control has no account system, no analytics SDK, and no telemetry.

- Microphone audio is transcribed and polished on-device by default.
- Settings, transcripts, custom modes, and imports live under `~/Library/Application Support/Ground Control`.
- Downloaded models live under `~/Library/Caches/Ground Control/models`.
- Network access is used only for update checks, model downloads you request, and cloud providers you configure.
- Cloud API keys are stored locally and masked in the interface.

## Updates and data safety

Ground Control checks signed GitHub Releases shortly after launch and every six hours.

1. A newer version downloads into a private staging directory with progress in a compact banner.
2. The updater verifies the Tauri minisign signature, strict semantic version, and SHA-256 digest.
3. **Restart to update** snapshots SQLite plus the imported-model manifest, stops the sidecar tree, replaces only the app bundle, and relaunches.
4. Three recent backups are retained. History, settings, downloaded models, providers, custom modes, and permissions stay in their existing data directories.

## Development

Requirements: macOS 14 or later for building, Xcode Command Line Tools, Rust, Node.js 22+, pnpm 9+, Python 3.12, and uv.

```bash
git clone https://github.com/GautamVhavle/Ground-Control.git
cd Ground-Control

pnpm install
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e "backend[all,dev,packaging]"

# Optional Phonon worker environment
bash scripts/macos/setup-phonon-dev.sh

# Run the desktop app
bash scripts/macos/dev.sh
```

### Fast local checks

```bash
bash scripts/macos/dev-check.sh corrections
bash scripts/macos/dev-check.sh clipboard
bash scripts/macos/dev-check.sh vad
bash scripts/macos/dev-check.sh overlay-ui
bash scripts/macos/dev-check.sh hotkeys
bash scripts/macos/dev-check.sh perf
```

### Full verification

```bash
.venv/bin/python -m pytest backend/tests/unit -q
pnpm --filter @ground-control/desktop typecheck
pnpm --filter @ground-control/desktop lint
pnpm --filter @ground-control/desktop test
cargo test --manifest-path apps/desktop/src-tauri/Cargo.toml
(cd landing-page && npm test && npm run build)
```

### Build the macOS app

```bash
bash scripts/macos/build-workers.sh --clean
bash scripts/macos/build-sidecar.sh --clean
bash scripts/macos/build-apple-polish.sh
bash scripts/macos/build-app.sh --skip-prepare
```

Build products are written under `apps/desktop/src-tauri/target/aarch64-apple-darwin/release/bundle/`. Continuous integration runs landing checks on Linux while one macOS runner executes frontend, Rust, and backend verification in parallel tracks.

## Project map

```text
apps/desktop/             Tauri shell, React interface, native Apple helper
backend/groundcontrol/    FastAPI service, pipeline, models, providers
backend/*_worker/         Isolated Phonon and Kokoro workers
assets/brand/             VectorCraft and Rive identity sources
assets/readme/            README banner and previews
docs/                     Architecture, testing, research, and release guides
landing-page/             Site deployed to GitHub Pages
scripts/macos/            Build, packaging, benchmarks, and isolated tests
```

## Roadmap

- [x] Phonon 2.5 English dictation on Apple silicon
- [x] Hold Option shortcut and native paste with clipboard restore
- [x] Deterministic cleanup plus adaptive Apple and Qwen Local Polish
- [x] On-demand models with a no-model installer
- [x] AI providers, model import, and OpenCode Go support
- [x] Verified background updates and pre-update data backup
- [x] Native glass interface and GitHub Pages site
- [ ] Developer ID signing and notarization
- [ ] Community plugin API
- [ ] Windows release after macOS is mature

## FAQ

<details>
<summary><b>Does Ground Control bundle any model?</b></summary>
<br />
No. The DMG contains compiled runtimes only. Onboarding downloads Phonon 2.5 English and waits for verified installation. Kokoro voice, other speech models, and polish models are optional downloads later.
</details>

<details>
<summary><b>Which shortcut starts dictation?</b></summary>
<br />
Press and hold Option. Release when you finish. The shortcut can be changed in Settings, but bare Option is the macOS default.
</details>

<details>
<summary><b>Why does Ground Control ask for Accessibility?</b></summary>
<br />
macOS requires Accessibility for the global Option listener and for posting Command+V into the app that owns your cursor.
</details>

<details>
<summary><b>Does Apple Foundation Models use Siri?</b></summary>
<br />
No. Ground Control uses Apple's FoundationModels framework directly on eligible macOS 26 Macs. Siri does not expose a general-purpose chat model API, and App Intents are a separate integration path.
</details>

<details>
<summary><b>Why did Qwen handle a dictation while Apple was selected?</b></summary>
<br />
Apple's model can be throttled by macOS under system load. Ground Control keeps Qwen warm as a fallback and reports the actual ready engine in the dashboard. Apple retries automatically after its cooldown.
</details>

<details>
<summary><b>Is it fully offline?</b></summary>
<br />
Yes after the models you use are downloaded. Phonon dictation, Default cleanup, local polish, history, and Kokoro voice run without a network connection. Cloud providers are optional.
</details>

<details>
<summary><b>How do updates preserve my data?</b></summary>
<br />
Updates replace only the app bundle. Settings, history, provider keys, custom transformations, downloaded models, and permissions remain in their data directories, with a pre-update SQLite and manifest snapshot as an extra safeguard.
</details>

## Contributing

Issues and focused pull requests are welcome. Read [CONTRIBUTING](docs/CONTRIBUTING.md), [DEVELOPMENT](docs/DEVELOPMENT.md), and [SECURITY](SECURITY.md) before changing runtime or packaging code.

<div align="center">
  <img src="assets/readme/logo-animation.gif" width="88" alt="Animated Ground Control mark" />
  <br />
  <b>If Ground Control makes your Mac feel faster, star the repository and share it with someone who types too much.</b>
  <br /><br />
  [Website](https://gautamvhavle.github.io/Ground-Control/) · [Releases](https://github.com/GautamVhavle/Ground-Control/releases) · [Issues](https://github.com/GautamVhavle/Ground-Control/issues)
</div>
