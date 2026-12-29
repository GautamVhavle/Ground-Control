# Apple Foundation Models vs Qwen2.5 for Ground Control Polish

Measured on 2026-12-30 on the development Mac.

## Verdict

Ground Control prefers Apple Foundation Models for Local Polish on eligible Macs because it is native, needs no model download, and corrected every deliberate error test on this Mac. Qwen2.5 0.5B Instruct through MLX was 4.5 times faster by median latency on the same five warm transcription cases and preserved the speaker's wording more faithfully in most examples.

Apple Foundation Models is selected by default on eligible Macs. Qwen stays installed and can be selected in **AI Providers** when lowest latency is the priority.

The integration follows Apple's official Foundation Models framework documentation: `SystemLanguageModel`, `LanguageModelSession`, and `GenerationOptions` are available on macOS 26 and later. Siri is not exposed as a general chat-model API; App Intents let Siri invoke actions exposed by an app. Ground Control therefore uses Foundation Models directly for on-device text correction and keeps Siri integration as a separate future App Intents feature.

## Test Machine

| Item | Value |
| --- | --- |
| Mac | Apple M1, 8 GB unified memory |
| macOS | 26.7.3, build 25G342 |
| Apple model eligibility | Available and enabled |
| Ground Control build | Source branch `feat/production-updates-polish-ui` |
| Qwen model | `mlx-community/Qwen2.5-0.5B-Instruct-4bit` installed in the Ground Control model cache |
| Apple runtime | Native `FoundationModels.SystemLanguageModel.default` helper compiled with the macOS 26 SDK and macOS 12 deployment target |

## Method

The fixture set is [polish-cases.json](fixtures/polish-cases.json). Both engines received the same five dictated inputs, the same mode labels, and the same system instruction. Each engine completed one warmup request before measurement. Each case ran three warm iterations. Latency is wall-clock request time measured in Python around the inference call, excluding model load and warmup. The tables report the nearest-rank p95 across all 15 measured requests.

Command:

```bash
PYTHONPATH=backend .venv-phonon/bin/python scripts/benchmark-corrections.py --runs 3
```

## Latency

| Engine | Median | p95 | Minimum | Maximum |
| --- | ---: | ---: | ---: | ---: |
| Qwen2.5 0.5B Instruct MLX | 115.9 ms | 193.1 ms | 106.6 ms | 193.1 ms |
| Apple Foundation Models | 516.6 ms | 594.5 ms | 424.2 ms | 594.5 ms |

Qwen was 4.5 times faster at the median. The Apple model was consistent, but every case took at least 424 ms after warmup. The Qwen median improved over older measurements because the MLX prompt-prefix cache is active in the current worker.

## Quality Review

| Case | Input | Qwen output | Apple output | Assessment |
| --- | --- | --- | --- | --- |
| Fillers, professional | `uh so lets meet on friday at three pm` | `Let's meet on Friday at three pm.` | `Meet on Friday at 3 PM.` | Qwen preserves the inclusive phrasing better. Apple normalizes the time but drops `let us`. |
| Request, friendly | `hey can you um send me the report tomorrow` | `Hey, can you send me the report tomorrow?` | `Sure thing! I'll send you the report tomorrow.` | Qwen keeps the request as written. Apple changes who is sending the report, which is a meaning change. |
| Self-correction | `send it to john no wait to sarah` | `Send it to John, no wait to Sarah.` | `Send it to Sarah, not John.` | Apple handles the spoken self-correction better. Qwen keeps both names in an awkward sentence. |
| Technical, casual | `deploy the api to staging then check the logs` | `deploy the api to staging, then check the logs.` | `Deploy the API to staging and check the logs.` | Both are usable. Apple capitalizes API correctly and reads more naturally. |
| Meeting notes | `we need to review the budget first then uh schedule the launch for next week` | `We need to review the budget first, then schedule the launch for next week.` | `Review the budget first, then schedule the launch for next week.` | Qwen preserves the original planning statement. Apple shortens it and changes the tone. |

Both engines produced identical outputs across their three iterations for every case. Apple's model is more likely to rephrase, so the existing fidelity guard still matters. Ground Control rejects oversized rewrites and falls back to deterministic cleanup when needed.

### Deliberate correction checks

Apple Foundation Models was also tested on intentionally incorrect input after warmup:

| Input | Output |
| --- | --- |
| `i dont think this is corect becuase we was going to the store` | `I don't think this is correct because we were going to the store.` |
| `uh so lets meet on friday at three pm no wait actually four pm` | `Let's meet on Friday at 4 pm.` |
| The captured seven-to-eight correction from the real Ground Control log | `Let's work on it at 8 o'clock today.` |

These checks verify that Local Polish now runs the selected LLM for Default mode after warmup. The deterministic cleanup remains the immediate first-run fallback while the model warms.

Apple requests are bounded to one second during normal dictation. If macOS throttles the on-device model, for example at very low battery or under heavy system load, Ground Control cools the helper down and falls back to the installed fast local model or deterministic cleanup instead of blocking the paste path.

## Recommendation

Use Apple Foundation Models as the default Local Polish engine on eligible Macs because it is built into macOS, downloads nothing, and corrected all deliberate mistake tests. Keep Qwen2.5 0.5B MLX as the recommended speed choice for users who prefer minimum latency. The benchmark does not justify claiming Apple is faster; the choice is about native integration and zero download.

## Limitations

- Apple does not expose a model version string through this API, so only OS build and framework availability are recorded.
- Three warm iterations per case are enough to compare this tiny editing task, not to claim a general language-model benchmark.
- No audio, speaker output, microphone input, or network request is involved in this benchmark.
