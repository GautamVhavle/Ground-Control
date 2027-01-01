<div align="center">

<img src="assets/readme/logo.png" width="88" alt="" />

# Ground Control

**Write with your voice on Mac.**

Hold <kbd>Option</kbd>, speak, then release to paste at your cursor.<br />
Dictate offline, rewrite in your own style, or ask a question and hear the answer.

[![Latest release](https://img.shields.io/github/v/release/GautamVhavle/Ground-Control?label=release&color=155eef)](https://github.com/GautamVhavle/Ground-Control/releases/latest)
[![macOS 12+](https://img.shields.io/badge/macOS-12%2B-24292f?logo=apple&logoColor=white)](docs/MACOS.md)
[![CI](https://img.shields.io/github/actions/workflow/status/GautamVhavle/Ground-Control/ci.yml?branch=main&label=CI)](https://github.com/GautamVhavle/Ground-Control/actions/workflows/ci.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-155eef)](LICENSE)

**[Download for Mac ↓](https://github.com/GautamVhavle/Ground-Control/releases/latest)** · [Browser demo](https://gautamvhavle.github.io/Ground-Control/demo/) · [Website](https://gautamvhavle.github.io/Ground-Control/)

<img src="assets/readme/dashboard.png" width="960" alt="Ground Control Dashboard showing the Option shortcut, a finished transcript and the five built-in writing styles" />

<sub>Ground Control · Dashboard with sample data</sub>

[Install](#install) · [Features](#what-is-inside) · [Privacy](#privacy) · [Models](#models-and-official-sources) · [Development](#development)

</div>

## Install

You'll need **an Apple silicon Mac running macOS 12 or later** and a microphone. Ground Control is free and open source. No Ground Control account or API key is required for dictation.

1. **Get the app.** Under [Releases → Assets](https://github.com/GautamVhavle/Ground-Control/releases/latest), download the file ending in `_aarch64.dmg`. Open it, drag **Ground Control** to **Applications**, then launch it.
2. **Set up speech.** Choose your microphone. Allow **Microphone** for recording and **Accessibility** for shortcuts and pasting. Download the suggested **Phonon 2.5 English** model and finish the voice test.
3. **Try it in TextEdit.** Click in a document, hold <kbd>Option</kbd> and say “The review is on Friday.” Release the key. The text appears where you were typing, and by default Ground Control restores your previous clipboard contents.

The first model download needs a connection. After setup, dictation works offline. You can add other models later in **Models**. See [Mac setup and troubleshooting](docs/MACOS.md) if the shortcut or paste doesn't work.

**Just curious?** The [browser demo](https://gautamvhavle.github.io/Ground-Control/demo/) tests transcription in one tab. It asks before downloading a separate 163 MB speech model. The Mac app adds global shortcuts, cross-app paste, writing modes and voice conversations.

## What is inside

**[New in 1.8.1](CHANGELOG.md)** · OpenCode Go setup now verifies the API key and selected model before connecting, and onboarding shows every speech provider in one organized list with logos. TinyASR and its 37 CPU packs arrived in 1.8.

| What you want to do           | How it works                                                                                                                                                                              |
| ----------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Dictate into a message**    | Hold <kbd>Option</kbd> while the cursor is in your email, chat, notes or editor. Change the shortcut in **Settings → Dictation shortcuts**.                                               |
| **Fix a slip or change tone** | Choose **Default**, **Professional**, **Friendly**, **Casual** or **Technical** in **Transformations**. Save a custom instruction for writing you do often.                               |
| **Work across languages**     | Use a compact TinyASR pack or a multilingual Whisper model to recognize speech. To write in a different language, connect an AI model and pick a target in **Translation**.               |
| **Get a written answer**      | Activate **Ask AI**, copy text, a screenshot or a supported document, then hold <kbd>Option</kbd> to ask. The reply lands in the active text field.                                       |
| **Have a conversation**       | Hold <kbd>Option</kbd> + <kbd>Space</kbd> for **Voice Agent**. Ask follow-ups, change the answer length or interrupt with the shortcut. Kokoro speaks locally with a choice of 41 voices. |
| **Find something you said**   | Search **History**, star a transcript, copy it into another app or delete it from your Mac.                                                                                               |

### From voice to typed text

> **You say** &nbsp; “Can we meet Thursday … sorry, Friday at four?”

| Choose                | Example output                                       |
| --------------------- | ---------------------------------------------------- |
| Default polish        | Can we meet **Friday at four**?                      |
| Friendly              | Would Friday at four work for you?                   |
| Professional + German | Wäre ein Treffen am Freitag um vier für Sie möglich? |
| Custom calendar title | Meeting request · Friday at four                     |

Plain dictation needs only a speech model. These examples use optional AI; wording varies by model. If the app rejects a polish result, it keeps the original transcript.

### Custom transformations

In **Transformations → New mode**, name your mode **Calendar title**, enter the instruction below and click **Create mode**. Select the mode and dictate a meeting request. The app substitutes your transcript for `{text}`.

```text
Write a one-line calendar title. Keep the corrected day and time.
Use only details the speaker gave. Return just the title.

{text}
```

<details>
<summary><strong>See the Transformations screen</strong></summary>

<img src="assets/readme/transformations.png" width="960" alt="Transformations screen with New mode, Smart Corrections, and the built-in styles you can pin to the Dashboard" />

_Desktop interface rendered with sample settings._

</details>

### Ask AI or talk to Voice Agent

Copy a note that says **“Review: Friday at four. Bring the prototype.”** In Ask AI mode, put the cursor in a reply and ask, “Can you draft a one-line confirmation?” Ground Control pastes the answer there. Or ask Voice Agent, “When’s the review?” and follow up with “What should I bring?”

Both features need a configured AI model. For spoken answers, download **Kokoro** as well. For screenshots, choose a model that supports images. Switch back to dictation after using Ask AI to write your own words again.

## Privacy

**Your Mac transcribes microphone audio locally.** Ground Control has no telemetry or analytics SDK. The app uses the network for requested model downloads, update checks and providers you configure.

| When you use…         | Where the work happens                                                                                                                                                                                                   |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Dictation and history | Speech recognition and transcript storage run on your Mac. The receiving app controls what it does with pasted text.                                                                                                     |
| Local AI              | With local models installed, you can polish text, generate answers and synthesize speech offline.                                                                                                                        |
| Cloud AI              | The chosen provider receives the text it needs and any included context. For questions, this can include clipboard contents, images, document text and previous conversation turns. Speech synthesis still runs locally. |

> [!IMPORTANT]
> **Voice Agent includes clipboard context by default.** Check what you've copied before asking a question. In Voice Agent settings, open **Memory & context** and disable **Use copied text, screenshots and documents** to turn this off. Screen Recording permission is optional for screenshot context.

<details>
<summary><strong>Data locations, updates and backups</strong></summary>

### Updates and data safety

Settings, history, custom modes and model registrations live under `~/Library/Application Support/Ground Control/`. Downloaded models live under `~/Library/Caches/Ground Control/models/`. If you need to diagnose a problem, the app's log viewer lets you search recent local logs. Review logs for sensitive information before sharing them. See [all Mac data locations](docs/MACOS.md#data-locations).

The updater checks GitHub Releases shortly after launch and every six hours. It verifies the update signature, version and SHA-256 digest. **Restart to update** backs up the database and model registrations, replaces the app bundle and relaunches. The three most recent backups are retained. Settings, history, models and permissions stay in place. If you're still on 1.2, [install a newer release manually](#install) to get the updater.

</details>

## Models and official sources

The installer contains runtimes. Model files download on demand and are checked locally. You can also import compatible model directories or files in **Models**. Removing an import leaves your original files intact.

| Task                        | Choices                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| --------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| English speech              | [Phonon 2.5 English](https://huggingface.co/FermionResearch/Phonon-2.5-English) by default, [Phonon-2](https://huggingface.co/FermionResearch/Phonon-2), [Phonon Nano](https://huggingface.co/FermionResearch/Phonon-Nano), [Phonon-1 Micro](https://huggingface.co/FermionResearch/Phonon-1-Micro), [Phonon-1](https://huggingface.co/FermionResearch/Phonon-1), or [Phonon-1 Big](https://huggingface.co/FermionResearch/Phonon-1-Big) |
| Compact multilingual speech | [Telegram TinyASR](https://huggingface.co/TelegramMessenger/TinyASR) with 37 official checksum-pinned packs across 74 language families. The Apache-2.0 Rust SIMD runtime runs on CPU only and each pack downloads on demand at about 31 to 48 MB.                                                                                                                                                                                       |
| Multilingual speech         | [Phonon 2.5 Multilingual](https://huggingface.co/FermionResearch/Phonon-2.5) for 25 languages, or [Whisper Tiny, Base, Small, Medium, Distil Large v3 and Large v3](https://huggingface.co/Systran) plus [Large v3 Turbo](https://huggingface.co/dropbox-dash/faster-whisper-large-v3-turbo) through faster-whisper and CTranslate2                                                                                                      |
| Local polish                | [Qwen2.5 1.5B](https://huggingface.co/mlx-community/Qwen2.5-1.5B-Instruct-4bit) for corrections, [Qwen2.5 0.5B](https://huggingface.co/mlx-community/Qwen2.5-0.5B-Instruct-4bit) for a smaller download, or Apple Foundation Models on eligible macOS 26 Macs                                                                                                                                                                            |
| AI on your Mac              | Ollama, LM Studio or llama.cpp with a compatible GGUF model                                                                                                                                                                                                                                                                                                                                                                              |
| Spoken replies              | [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) with its voice pack                                                                                                                                                                                                                                                                                                                                                              |

Phonon cards use the original Fermion Research mark, TinyASR cards use the Telegram mark, and Whisper cards use the OpenAI Whisper mark. Source notes are recorded in `apps/desktop/public/models/NOTICE.txt`. Imported Phonon 2, 2.5 English, 2.5 Multilingual, Nano and Phonon-1 folders, CTranslate2 Whisper folders and one-pack TinyASR folders load by reference from any folder name. Removing an import leaves the original files intact.

Configure optional services in **AI Providers**. Options include OpenAI, Anthropic, Gemini, Azure OpenAI, OpenCode Go and OpenAI-compatible endpoints. External services may require their own accounts, subscriptions or API keys.

<details>
<summary><strong>Apple Foundation Models, Qwen and measured performance</strong></summary>

### Apple Foundation Models and Qwen

Ground Control uses Apple's FoundationModels framework directly. If macOS throttles the Apple model, a ready Qwen fallback can handle the request. The Dashboard shows which engine is ready. See the [five-case comparison, including examples where meaning changed](docs/reports/apple-foundation-models-vs-qwen.md).

### Performance

These measurements came from the installed app on an **8 GB Apple M1**. Hardware, workload, speech length and model choice affect timing. The rows measure different paths; they aren't additive.

| Measurement                                         |                         Result |
| --------------------------------------------------- | -----------------------------: |
| Cold launch to backend health                       |                      Under 1 s |
| First Tauri WebSocket                               |                    About 2.2 s |
| Phonon 2.5 background load                          |                      3.5–4.0 s |
| Installed dictation, first measured run             |                         517 ms |
| Installed dictation, warm                           |                     440–457 ms |
| Default cleanup, warm                               |                     185–350 ms |
| Two-pass tone transformation, warm                  |                     445–805 ms |
| Speech recognition, cleanup and paste into TextEdit |                   About 850 ms |
| Qwen2.5 0.5B tone rewrites, warm                    |                     191–624 ms |
| Qwen2.5 0.5B benchmark                              | 115.9 ms median · 193.1 ms p95 |
| Apple Foundation Models benchmark                   | 516.6 ms median · 594.5 ms p95 |

</details>

## Development

The Mac **build** requires macOS 14+, Xcode Command Line Tools, Rust, Node.js 22.22.2+ on the 22.x line, pnpm 9, Python 3.12 and [uv](https://docs.astral.sh/uv/). See the [Mac development guide](docs/MACOS.md#development-setup) for toolchain checks and permissions.

```bash
git clone https://github.com/GautamVhavle/Ground-Control.git
cd Ground-Control
pnpm install
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e "backend[all,dev,packaging]"
bash scripts/macos/setup-phonon-dev.sh  # Optional for Whisper-only development
bash scripts/macos/dev.sh
```

<details>
<summary><strong>Architecture and project map</strong></summary>

### Architecture

The Tauri shell owns the macOS shortcut and paste permissions. A Python/FastAPI sidecar coordinates speech recognition, optional AI processing and local SQLite history. Phonon, TinyASR and Kokoro run in separate workers.

```mermaid
flowchart LR
    Mic[Microphone] --> Speech[Local speech recognition]
    Speech -->|Plain dictation| Paste[Active text field]
    Speech -->|Optional| AI[Local or configured AI]
    AI -->|Rewrite, translation or Ask AI| Paste
    AI -->|Voice Agent| Voice[Local Kokoro speech]
```

### Project map

| Directory                       | Contents                                                                   |
| ------------------------------- | -------------------------------------------------------------------------- |
| [apps/desktop](apps/desktop/)   | React and TypeScript UI, Tauri 2, Rust and native Apple helper             |
| [backend](backend/)             | FastAPI, speech and voice workers, pipeline, providers, models and history |
| [scripts/macos](scripts/macos/) | Local checks, benchmarks, packaging and release scripts                    |
| [landing-page](landing-page/)   | GitHub Pages site and browser speech demo                                  |
| [assets/brand](assets/brand/)   | Brand artwork, icon sources and motion assets                              |

[Architecture](docs/ARCHITECTURE.md) · [API reference](docs/API.md) · [Database](docs/DATABASE.md)

</details>

<details>
<summary><strong>Run tests or build the Mac app</strong></summary>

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
```

For the website, run these commands from `landing-page/`:

```bash
npm ci
npm run lint
npm test
VITE_BASE=/Ground-Control/ npm run build
```

### Build the macOS app

```bash
bash scripts/macos/build-workers.sh --clean
bash scripts/macos/build-sidecar.sh --clean
bash scripts/macos/build-apple-polish.sh
bash scripts/macos/build-app.sh --skip-prepare
```

See [bundle paths and signing](docs/MACOS.md#building-the-app) and the [testing guide](docs/TESTING.md).

</details>

**Working on a change?** Start with the [contributor guide](docs/CONTRIBUTING.md), [development notes](docs/DEVELOPMENT.md) and [open issues](https://github.com/GautamVhavle/Ground-Control/issues). Report security concerns through the [security policy](SECURITY.md).

---

<div align="center">

**[Get Ground Control](https://github.com/GautamVhavle/Ground-Control/releases/latest)** · [What's new](CHANGELOG.md) · [Roadmap](https://gautamvhavle.github.io/Ground-Control/roadmap/) · [Community](https://gautamvhavle.github.io/Ground-Control/community/)

</div>
