# API Reference

The Python backend exposes both HTTP REST and WebSocket APIs for the React frontend.

## Base URL

```
http://localhost:8741
```

The port is configurable via application settings.

## REST Endpoints

### System

| Method | Path               | Description                        |
| ------ | ------------------ | ---------------------------------- |
| GET    | `/api/health`      | Health check and service uptime    |
| GET    | `/api/system/info` | GPU, disk, process, and platform   |
| GET    | `/api/system/capabilities` | OS, arch, RAM, free disk, GPU and worker availability used for model compatibility |
| GET    | `/api/system/permissions` | macOS Accessibility / Screen Recording / Microphone status (`null` off macOS) |
| GET    | `/api/logs`        | Tail of the current backend log file |

Notes
- `GET /api/system/info` detects the GPU through ctranslate2 and `nvidia-smi` (no PyTorch). The result is cached for the process lifetime, and `cuda_version` is always `null`.
- `GET /api/system/capabilities` returns `platform`, `arch`, `ram_total_mb`, `disk_free_mb`, `has_cuda_gpu`, `gpu_name`, `phonon_worker_available`, `tinyasr_worker_available` and `voice_worker_available`. It is the same profile used to judge each model in `GET /api/models`.
- `GET /api/logs?lines=N` (1–5000, default 500) returns `lines`, `log_file` and `total_lines` from the daily file `groundcontrol_YYYY-MM-DD.log`. Logs are not stored in the database.
- `GET /api/health` returns `status`, `version`, `uptime_seconds`, `modules` and `speech_model` (`idle` \| `loading` \| `ready` \| `error`). The speech model loads in the background after startup, so the endpoint answers immediately and `status` stays `ok` while `speech_model` is `loading`.

### Settings

| Method | Path            | Description                             |
| ------ | --------------- | --------------------------------------- |
| GET    | `/api/settings` | Get the full settings snapshot          |
| PATCH  | `/api/settings` | Merge a partial update into all sections |

Notes
- The PATCH endpoint accepts a JSON body with any subset of sections: `general`, `speech`, `llm`, `audio`, `clipboard`, `downloads`, `advanced`, `hotkeys`, `updates`. Only provided keys are merged; others are preserved.
- `updates.auto_check` (`bool`, default `true`) and `updates.dismissed_version` (`string | null`, default `null`) remain readable and writable for settings compatibility. The browser-managed update UI ignores both fields: it makes no updater-feed request and opens the GitHub releases page when the user selects **Check for updates**. `dismissed_version` retains its validation rule (digit first, then 1–64 characters from `[0-9A-Za-z.+-]`); invalid stored values load as `null` without discarding other settings. Settings stored without an `updates` section retain the existing defaults.
- `speech.beam_size` (`null` or 1–10) sets the Whisper beam width. `null` means automatic: 1 on CPU, 5 on CUDA. It applies to the next transcription. `advanced.cpu_threads` and `advanced.gpu_enabled` apply on the next model load; the model is not reloaded automatically.
- `advanced.log_level` sets the minimum level written to the log file (default `INFO`).
- On Windows, changing `general.start_on_login` triggers an immediate sync to the user startup registry (HKCU\Software\Microsoft\Windows\CurrentVersion\Run). On next app start, the registry state is reconciled back to the database to handle external edits.

### Speech

| Method | Path                   | Description                               |
| ------ | ---------------------- | ----------------------------------------- |
| GET    | `/api/speech/status`   | Speech engine status (loaded, device, etc.) |
| GET    | `/api/speech/languages`| Supported ISO 639-1 language codes        |
| POST   | `/api/speech/load`     | Load a speech model by registry id        |
| POST   | `/api/speech/unload`   | Unload the currently loaded model         |

`POST /api/speech/load` body:

```json
{ "model_id": "phonon-2", "device": "auto" }
```

- `model_id` is a registry id (`phonon-2`, `whisper-small`, ...). `device` is `auto` (default), `cpu` or `cuda`.
- The legacy `{ "model_size": "small" }` is still accepted and mapped to `whisper-small`; `model_id` wins when both are sent. A body with neither returns 422.
- Returns 404 for an unknown id and 409 when the model is not installed. Both are checked before anything is unloaded, so the current model stays loaded.
- On success the normalised id (e.g. `whisper-small`) is persisted as `speech.active_model_id`. Returns 503 if the load fails.

`GET /api/speech/status` (and the `POST /api/speech/load` response) body:

```json
{
  "is_loaded": true,
  "is_loading": false,
  "model_id": "phonon-2",
  "engine": "phonon",
  "display_name": "Phonon-2",
  "languages": ["en"],
  "model_size": null,
  "device": "cpu",
  "compute_type": "int6-packed",
  "fallback_from": null,
  "language_supported": true
}
```

- The model fields are `null` while no model is loaded.
- `model_size` is the Whisper size (e.g. `small`) for Whisper models and `null` for other engines.
- `fallback_from` is the id that failed to load when the loaded model is its startup fallback; it is `null` after any later load or when no fallback occurred.
- `language_supported` is `false` only when the loaded model lists `languages` and none of them matches the base code of `settings.speech.language` (case-insensitive, so `en-US` matches `en`). It is `true` when `languages` is `null` or empty, when the language is `auto`, and when no model is loaded. When it turns `false` the backend logs one warning per (model, language) change; clients can use it to show an inline English-only notice (the desktop UI will do so from P3.5).

Notes
- Startup, `POST /api/speech/load` and `POST /api/speech/unload` share one coordinator, so they never overlap: a request made while a load is running (including the startup load) returns 409. Both return 503 if the speech engine is not initialised.
- `GET /api/speech/status` reports `is_loading` while a load is in progress.
- A recording stopped while the model is still loading waits up to 30 s on the pipeline thread; on timeout `pipeline_skipped` is broadcast with `{"reason": "model_loading"}`. If the load ended in an error, `pipeline_skipped` is broadcast with `{"reason": "model_error"}` instead.

### LLM

| Method | Path                     | Description                                |
| ------ | ------------------------ | ------------------------------------------ |
| GET    | `/api/llm/status`        | LLM provider status and enabled flag       |
| POST   | `/api/llm/initialize`    | Initialise provider (load model/connect)   |
| POST   | `/api/llm/provider-models` | Verify provider access and fetch its live model list |
| POST   | `/api/llm/shutdown`      | Shut down provider and free resources      |
| POST   | `/api/llm/toggle`        | Enable/disable LLM post-processing         |
| GET    | `/api/llm/providers`     | Auto-detect available providers            |
| POST   | `/api/llm/generate`      | Ad-hoc generation with active provider     |
| GET    | `/api/llm/modes`         | List built-in and custom modes             |
| POST   | `/api/llm/modes`         | Create a custom mode                       |
| PATCH  | `/api/llm/modes/{id}`    | Update a mode (name, emoji, prompt, flags) |
| DELETE | `/api/llm/modes/{id}`    | Delete a custom mode                       |
| POST   | `/api/llm/modes/active`  | Set the active mode                        |
| POST   | `/api/llm/modes/{id}/favourite` | Toggle favourite on a mode           |
| POST   | `/api/llm/modes/{id}/pin`       | Toggle dashboard pin on a mode       |

- The built-in `voice_agent` mode ("Ground Control Voice Agent") cannot have its prompt edited through `PATCH /api/llm/modes/voice_agent` (422). Its personality is `voice_agent.system_prompt` in the settings.
- OpenCode Go requires a non-empty API key before `/api/llm/provider-models` returns the catalog. The route verifies the key through the authenticated usage endpoint, returning 400 for a missing key and 401 for a rejected key. Provider initialization also requires a selected model that exists in the live catalog.
- Activating `voice_agent` through `POST /api/llm/modes/active` starts loading the voice engine in the background.
- **Ask AI** receives the clipboard snapshot taken when recording starts:
  - copied text;
  - screenshots and images (registered `PNG` format or `CF_DIB`/`CF_DIBV5`), downscaled to 1568 px on the long edge;
  - files copied in Explorer: image files, plus text, code, PDF (≤ 30 pages) and DOCX documents, with 40 000 characters of text at most.

  Images go to vision-capable providers through streaming chat. If the model rejects them, the question is retried once without the images. Text-only prompts are unchanged.

### Voice Agent

| Method | Path                         | Description                                                   |
| ------ | ---------------------------- | ------------------------------------------------------------- |
| GET    | `/api/agent/status`          | Voice engine state, thinking/speaking, memory, default prompt |
| GET    | `/api/agent/voices`          | Selectable Kokoro voices (best of each language first)        |
| POST   | `/api/agent/voices/preview`  | Speak a sample: `{voice, speed?, text?}` → 202                |
| POST   | `/api/agent/ask`             | Answer a typed question out loud: `{text}` → 202 `{turn_id}`  |
| POST   | `/api/agent/stop`            | Stop speaking and cancel the answer → `{ok}`                  |
| POST   | `/api/agent/replay`          | Speak the last answer again → `{ok}`                          |
| POST   | `/api/agent/engine/start`    | Load the voice engine in the background → 202                 |
| GET    | `/api/agent/conversation`    | Remembered exchanges `{conversation_id, turns[], max_turns}`  |
| DELETE | `/api/agent/conversation`    | Start a new conversation → 204                                |

Errors:
- `503` when the agent is not available;
- `409` from `/voices/preview` while the voice engine is loading, and from `/ask` when the LLM is disabled;
- `422` for an unknown voice or invalid input.

`AgentStatusResponse` fields: `engine_state` (`unavailable` | `stopped` | `loading` | `ready` | `error`), `engine_error`, `thinking`, `speaking`, `conversation_id`, `turns`, `max_turns`, `last_question`, `last_answer`, `default_system_prompt`.

Settings section `voice_agent` (through `GET`/`PATCH /api/settings`):

| Key | Default | Notes |
| --- | --- | --- |
| `system_prompt` | friendly spoken assistant | 1–8000 chars |
| `voice` | `af_heart` | must be a catalog voice |
| `speed` | `1.0` | 0.5–2.0 |
| `volume` | `0.9` | 0–1, applied live |
| `answer_length` | `balanced` | `short` (160 tokens), `balanced` (350), `detailed` (800) |
| `memory_turns` | `5` | 1–10 exchanges sent back as context |
| `idle_reset_minutes` | `30` | 0 = never start a new conversation automatically |
| `include_clipboard_context` | `true` | copied text, screenshots and documents |
| `remember_last_image` | `false` | re-send the last image with follow-up questions (RAM only); off so an image is sent once |
| `interrupt_on_hotkey` | `true` | the record hotkey stops the agent speaking |
| `show_captions` | `true` | live captions in the Dashboard widget |
| `output_device_id` | `null` | `null` = `audio.output_device_id`, applied live |

In Voice Agent mode nothing is copied or pasted. The question and the spoken answer are stored as one History row (`raw_text` = question, `corrected_text` = answer).

### Models

| Method | Path                          | Description                                     |
| ------ | ----------------------------- | ----------------------------------------------- |
| GET    | `/api/models`                 | List models (filter by installed/type)          |
| GET    | `/api/models/engines`         | List engine providers, runtimes, hardware, formats and current availability |
| GET    | `/api/models/disk-usage`      | Disk usage and model directory path             |
| GET    | `/api/models/{model_id}`      | Get model details                               |
| POST   | `/api/models/import`          | Import/register a local model file              |
| DELETE | `/api/models/{model_id}`      | Delete a model                                  |
| POST   | `/api/models/{model_id}/download` | Download only this catalog model (pinned files, SHA-256 verified) |
| POST   | `/api/models/refresh`         | Re-scan model directory and update installed    |

No model ships with the installer. `GET /api/models` returns the catalog entries across speech, polish, local AI and voice plus imported models. `GET /api/models/engines` reports runtime availability separately from installed model counts. A catalog model is `is_installed: true` only after the user downloads it and every pinned file exists at its exact size.

Model entries (`ModelInfoResponse`) include `id`, `name`, `model_type`, `path`, `size_bytes`, `is_installed`, `is_active`, `description`, `tags`, `download_url`, `compatibility` and the speech fields:

- `engine`: engine that runs the model (`phonon`, `tinyasr`, `whisper`, `correction`, `llama_cpp` or `voice`).
- `provider`: display provider such as Fermion Research, Telegram, OpenAI Whisper, Qwen, llama.cpp or Kokoro.
- `languages`: ISO 639-1 codes the model supports, or `null` when unrestricted or unknown.
- `is_default`: `true` for the model used on a fresh install (`phonon-2.5-en`).
- `compatibility`: `{level, summary, reasons}` for catalog models, or `null` otherwise. `level` is `compatible`, `limited` (runs, below the recommended RAM) or `unsupported` (wrong OS/architecture, missing worker, or not enough free disk). `reasons` lists each blocker/warning in plain language.

`POST /api/models/{model_id}/download` starts downloading **only** that model and returns `202` with `{model_id, job_ids, state}` (`job_ids` has one entry per pinned file, or one archive job for Phonon-2). TinyASR downloads the single speech pack and its Silero VAD, tinylid and tinypar helper files from the pinned Hugging Face revision. Progress and completion arrive as the normal `download_progress` / `download_complete` / `download_error` WebSocket events, tagged with `model_id`. Errors: `404` unknown model, `409` already installed, already downloading, or `compatibility.level == "unsupported"` (the detail explains why), `400` model has no download source.

`DELETE /api/models/{model_id}` removes the downloaded catalog directory (the entry stays in the catalog and can be downloaded again) or removes an imported model from the catalog.

### History

| Method | Path                        | Description                              |
| ------ | --------------------------- | ---------------------------------------- |
| GET    | `/api/history`              | List transcripts (paginated, filterable) |
| GET    | `/api/history/:id`          | Get single transcript                    |
| DELETE | `/api/history/:id`          | Delete transcript                        |
| POST   | `/api/history/:id/favorite` | Toggle favorite                          |
| PUT    | `/api/history/:id/tags`     | Update tags                              |
| GET    | `/api/history/search`       | Full-text search                         |
| GET    | `/api/history/export`       | Export transcripts                       |
| POST   | `/api/history/import`       | Import transcripts                       |
| GET    | `/api/history/stats`        | Aggregate transcript statistics          |

Each history record (list, search, get, favorite and tag responses) has the fields `id`, `created_at`, `language`, `speech_model`, `llm_model`, `raw_text`, `corrected_text`, `latency_ms`, `stt_latency_ms`, `audio_duration_ms`, `device`, `favorite` and `tags`.

- `speech_model`: id of the model that actually produced the text (the engine's `model_id`), not the configured setting.
- `latency_ms`: end-to-end pipeline time in milliseconds.
- `stt_latency_ms`: speech-to-text stage time in milliseconds; `null` for records created before migration 0003 or imported from older exports.

`GET /api/history/export` (JSON and CSV) includes `stt_latency_ms`. `POST /api/history/import` accepts it as optional; exports without the key import with `null`.

`GET /api/history/stats` aggregates every stored transcript in SQL. Word count uses
`corrected_text`, falling back to `raw_text`, and splits on whitespace. Every field is `0`
when there are no transcripts.

```json
{
  "total_count": 128,
  "total_audio_duration_ms": 934500.0,
  "average_latency_ms": 412.7,
  "total_word_count": 9215
}
```

### Downloads

| Method | Path                          | Description            |
| ------ | ----------------------------- | ---------------------- |
| GET    | `/api/downloads`              | List downloads         |
| GET    | `/api/downloads/{id}`         | Get a specific job     |
| POST   | `/api/downloads/start`        | Start download         |
| POST   | `/api/downloads/{id}/pause`   | Pause download         |
| POST   | `/api/downloads/{id}/resume`  | Resume download        |
| DELETE | `/api/downloads/{id}`         | Cancel/delete download |

### Audio

| Method | Path                          | Description                           |
| ------ | ----------------------------- | ------------------------------------- |
| GET    | `/api/audio/devices`          | List audio input devices              |
| GET    | `/api/audio/output-devices`   | List audio output devices             |
| POST   | `/api/audio/mic-test/start`   | Start microphone test                 |
| POST   | `/api/audio/mic-test/stop`    | Stop microphone test                  |
| GET    | `/api/audio/mic-test/audio`   | Get last mic-test audio (base64 WAV)  |

### Hotkeys

| Method | Path                  | Description                                        |
| ------ | --------------------- | -------------------------------------------------- |
| GET    | `/api/hotkeys`        | List hotkey bindings (all actions, `null` if unbound) |
| PUT    | `/api/hotkeys/{action}` | Bind a key combination to `record` or `cancel` and persist it |
| DELETE | `/api/hotkeys/{action}` | Remove the binding for an action and persist it  |
| POST   | `/api/hotkeys/reload` | Restart the global hotkey listener (`{"reloaded": true}`) |

Notes
- `POST /api/hotkeys/reload` stops and restarts the pynput listener so it re-checks macOS Accessibility trust (pynput only checks when its event tap is created). Registered bindings are kept. Called by the macOS permissions card's **Recheck** after Accessibility is granted.

## WebSocket

### Connection

```
ws://localhost:8741/ws
```

### Event Types (Server → Client)

All messages share the shape:

```
{ "type": "<one of the following>", "payload": { /* event-specific */ } }
```

| Type                       | Description                                  |
| -------------------------- | -------------------------------------------- |
| `pipeline_started`         | Pipeline run began                           |
| `pipeline_skipped`         | Pipeline skipped (reason in payload)         |
| `transcription_result`     | Final transcription text                     |
| `transcription_progress`   | Streaming segment and accumulated text       |
| `status_update`            | Backend status update                        |
| `device_change`            | Audio device changed                         |
| `vad_result`               | Voice activity detection result              |
| `download_progress`        | Download progress update                     |
| `download_complete`        | Download finished                            |
| `download_error`           | Download failed                              |
| `speech_model_loading`     | Speech model loading started                 |
| `speech_model_loaded`      | Speech model successfully loaded             |
| `speech_model_error`       | Speech model load failed                     |
| `speech_model_unloaded`    | Speech model unloaded                        |
| `agent_turn_started`       | Voice Agent began answering                  |
| `agent_response_delta`     | The answer so far (throttled to ~60 ms)      |
| `agent_speech_started`     | Audio started playing                        |
| `agent_speech_level`       | Output level 0–1 (≤ 20 Hz)                   |
| `agent_speech_finished`    | Audio finished or was interrupted            |
| `agent_turn_completed`     | Turn finished (answer, metrics, memory)      |
| `agent_error`              | User-safe error of a turn                    |
| `agent_notice`             | `voice_unavailable`, `conversation_reset`    |
| `voice_engine_status`      | Voice engine state changed                   |

Voice Agent payloads:

- `agent_turn_started`: `{turn_id, question, context_summary, memory: {turns, max}}`
- `agent_response_delta`: `{turn_id, text}` (`text` is the whole answer so far)
- `agent_speech_started`: `{turn_id}`
- `agent_speech_level`: `{turn_id, level}`
- `agent_speech_finished`: `{turn_id, interrupted}`
- `agent_turn_completed`: `{turn_id, answer, interrupted, error, text_only, metrics: {stt_ms, llm_ttft_ms, first_audio_ms, total_ms, chunks}, memory}`
- `agent_error`: `{turn_id, code, message}` with `code` one of `llm_disabled`, `llm_failed`, `internal`
- `agent_notice`: `{code, turn_id?, message?, memory?}`
- `voice_engine_status`: `{state, error}`

`pipeline_started` payload: `{context_summary}`, a label of the captured context such as `"screenshot"`, `"report.pdf"` or `"copied text"`, or `null`.

`transcription_result` payload: `{ "text", "raw_text", "corrected_text", "language", "audio_duration_seconds", "speech_ratio", "model_id", "model_name", "engine", "stt_latency_seconds", "total_latency_seconds", "copied_to_clipboard", "pasted", "context_summary", "mode_id" }`. `mode_id` is `"voice_agent"` when the transcript is a question for the Voice Agent; otherwise it is `null`.

- `model_id`: id of the model that actually produced the text (e.g. `"whisper-small"`, `"phonon-2"`), taken from the engine's result, not from settings. `null` if the engine did not report one.
- `model_name`: human-readable name from the engine metadata; falls back to `model_id`, `null` only when both are unknown.
- `engine`: `"whisper"` or `"phonon"`; `null` if not reported.
- `stt_latency_seconds`: wall-clock time of the speech-to-text stage in seconds (always a number).

Speech model payloads:

- `speech_model_loading`: `{ "model_id": "phonon-2" }`. A second event follows with the fallback id when a startup fallback begins.
- `speech_model_loaded`: `{ "model_id", "engine", "display_name", "device", "compute_type", "load_ms", "fallback_from" }`. `fallback_from` is the id that failed when a fallback was loaded instead, else `null`; the engine fields are `null` if the metadata could not be read.
- `speech_model_error`: `{ "model_id", "error" }`.
- `speech_model_unloaded`: `{}`.

### Event Types (Client → Server)

| Event       | Description                 |
| ----------- | --------------------------- |
| `subscribe` | Subscribe to event channels |
| `ping`      | Keep-alive                  |

### Message Format

```json
{
  "type": "transcription.completed",
  "timestamp": "2024-01-01T00:00:00Z",
  "data": {
    "id": 1,
    "raw_text": "hello world",
    "corrected_text": "Hello, world.",
    "latency_ms": 450,
    "speech_model": "whisper-base",
    "llm_model": "llama-3.2-1b"
  }
}
```
