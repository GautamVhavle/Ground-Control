# Database Schema

Ground Control uses SQLite for all persistent data. The database file is stored in the user's application data directory.

## Tables

### Settings

Application configuration stored as key-value pairs.

| Column     | Type             | Description        |
| ---------- | ---------------- | ------------------ |
| key        | TEXT PRIMARY KEY | Setting identifier |
| value      | TEXT NOT NULL    | JSON-encoded value |
| updated_at | TEXT NOT NULL    | ISO 8601 timestamp |

### SpeechModels

Registered speech-to-text models.

| Column          | Type             | Description                  |
| --------------- | ---------------- | ---------------------------- |
| id              | TEXT PRIMARY KEY | Unique model ID              |
| name            | TEXT NOT NULL    | Display name                 |
| engine          | TEXT NOT NULL    | Engine type (whisper, etc.)  |
| size            | TEXT NOT NULL    | Model size variant           |
| path            | TEXT NOT NULL    | Local file path              |
| language        | TEXT             | Supported language or "auto" |
| downloaded_at   | TEXT NOT NULL    | ISO 8601 timestamp           |
| file_size_bytes | INTEGER NOT NULL | Size on disk                 |
| metadata        | TEXT             | JSON metadata                |

### LLMModels

Registered LLM models.

| Column          | Type             | Description                       |
| --------------- | ---------------- | --------------------------------- |
| id              | TEXT PRIMARY KEY | Unique model ID                   |
| name            | TEXT NOT NULL    | Display name                      |
| provider        | TEXT NOT NULL    | Provider type                     |
| path            | TEXT             | Local file path (NULL for remote) |
| parameters      | TEXT             | JSON configuration                |
| downloaded_at   | TEXT             | ISO 8601 timestamp                |
| file_size_bytes | INTEGER          | Size on disk                      |
| metadata        | TEXT             | JSON metadata                     |

### Transcripts

All transcription records.

| Column            | Type                       | Description                          |
| ----------------- | -------------------------- | ------------------------------------ |
| id                | INTEGER PRIMARY KEY        | Auto-increment ID                    |
| created_at        | TEXT NOT NULL              | ISO 8601 timestamp                   |
| language          | TEXT                       | Detected language                    |
| speech_model      | TEXT NOT NULL              | Model that actually ran the STT      |
| llm_model         | TEXT                       | Model used for correction (nullable) |
| raw_text          | TEXT NOT NULL              | Direct STT output                    |
| corrected_text    | TEXT                       | LLM-corrected text (nullable)        |
| latency_ms        | REAL NOT NULL              | Total processing time                |
| audio_duration_ms | REAL NOT NULL              | Audio length                         |
| device            | TEXT NOT NULL              | Microphone used                      |
| favorite          | INTEGER NOT NULL DEFAULT 0 | Boolean flag                         |
| tags              | TEXT                       | JSON array of tags                   |
| stt_latency_ms    | REAL                       | STT stage time (NULL before v3)      |

`speech_model` records the model id reported by the engine that produced the text, so it differs from the `speech.active_model_id` setting after a fallback. `stt_latency_ms` is the speech-to-text stage wall clock in milliseconds; `latency_ms` remains the end-to-end total. Rows created before migration 0003 have `stt_latency_ms = NULL`.

### Downloads

Active and completed download records.

| Column           | Type                       | Description                                 |
| ---------------- | -------------------------- | ------------------------------------------- |
| id               | TEXT PRIMARY KEY           | Unique download ID                          |
| model_id         | TEXT NOT NULL              | Target model ID                             |
| url              | TEXT NOT NULL              | Source URL                                  |
| status           | TEXT NOT NULL              | pending/downloading/paused/completed/failed |
| progress         | REAL NOT NULL DEFAULT 0    | 0.0 to 1.0                                  |
| total_bytes      | INTEGER                    | Expected size                               |
| downloaded_bytes | INTEGER NOT NULL DEFAULT 0 | Bytes received                              |
| started_at       | TEXT NOT NULL              | ISO 8601 timestamp                          |
| completed_at     | TEXT                       | ISO 8601 timestamp                          |
| error            | TEXT                       | Error message if failed                     |

### Favorites

Quick-access bookmarked transcripts.

| Column        | Type                | Description          |
| ------------- | ------------------- | -------------------- |
| transcript_id | INTEGER PRIMARY KEY | FK to Transcripts.id |
| created_at    | TEXT NOT NULL       | ISO 8601 timestamp   |

### RecentSearches

History search term cache.

| Column      | Type                | Description        |
| ----------- | ------------------- | ------------------ |
| id          | INTEGER PRIMARY KEY | Auto-increment ID  |
| query       | TEXT NOT NULL       | Search query       |
| searched_at | TEXT NOT NULL       | ISO 8601 timestamp |

### Benchmarks

Model performance records.

| Column      | Type                | Description        |
| ----------- | ------------------- | ------------------ |
| id          | INTEGER PRIMARY KEY | Auto-increment ID  |
| model_id    | TEXT NOT NULL       | Model identifier   |
| model_type  | TEXT NOT NULL       | "speech" or "llm"  |
| metric      | TEXT NOT NULL       | Metric name        |
| value       | REAL NOT NULL       | Metric value       |
| unit        | TEXT NOT NULL       | Metric unit        |
| recorded_at | TEXT NOT NULL       | ISO 8601 timestamp |
| metadata    | TEXT                | JSON context       |

### agent_turns

Voice Agent conversation memory (migration 0004). One row per question/answer exchange. The agent sends the newest `voice_agent.memory_turns` rows of the current conversation back to the LLM as context. A conversation resumes after a restart if its last exchange is within `voice_agent.idle_reset_minutes`. Images are never stored.

| Column          | Type                              | Description                                         |
| --------------- | --------------------------------- | --------------------------------------------------- |
| id              | INTEGER PRIMARY KEY AUTOINCREMENT | Row id (orders exchanges)                           |
| conversation_id | TEXT NOT NULL                     | Conversation the exchange belongs to                |
| created_at      | TEXT NOT NULL                     | ISO 8601 UTC timestamp                              |
| question        | TEXT NOT NULL                     | Spoken (transcribed) or typed question              |
| answer          | TEXT NOT NULL                     | Answer text (partial when interrupted)              |
| interrupted     | INTEGER NOT NULL DEFAULT 0        | 1 when the user interrupted the answer              |
| context_summary | TEXT                              | Label of attached context (e.g. `screenshot`)       |
| llm_model       | TEXT                              | Model that answered                                 |
| voice           | TEXT                              | Voice that spoke the answer                         |
| stt_ms          | REAL                              | Speech-to-text latency                              |
| llm_ttft_ms     | REAL                              | Question → first LLM token                          |
| first_audio_ms  | REAL                              | Question → speech started                           |
| total_ms        | REAL                              | Question → turn finished                            |

## Indexes

- `idx_transcripts_created_at` on Transcripts(created_at)
- `idx_transcripts_favorite` on Transcripts(favorite) WHERE favorite = 1
- `idx_transcripts_language` on Transcripts(language)
- `idx_downloads_status` on Downloads(status)
- `idx_benchmarks_model` on Benchmarks(model_id, model_type)
- `idx_agent_turns_conversation` on agent_turns(conversation_id, id)

## Migrations

Database migrations are managed programmatically. Each migration is a numbered Python module in `groundcontrol/database/migrations/`. The database tracks the current schema version in a `_migrations` table.

| Version | Module                 | Description                                                                                                                          |
| ------- | ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| 1       | `0001_initial`         | Initial schema                                                                                                                       |
| 2       | `0002_drop_logs_table` | Drops the unused `logs` table and `idx_logs_timestamp`. Application logs are written to rotating files under the log directory only. |
| 3       | `0003_transcript_stt_latency` | Adds nullable `transcripts.stt_latency_ms REAL`. Existing rows keep `NULL`. Skips the `ALTER` when the column already exists.        |
| 4       | `0004_agent_turns` | Adds the `agent_turns` table and `idx_agent_turns_conversation` for Voice Agent memory. |
