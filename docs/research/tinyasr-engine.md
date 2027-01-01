# TinyASR engine and model research

Research date: 2027-01-01

## Primary sources

- Telegram TinyASR model repository at Hugging Face revision `688bb321efd4609a4ff1378647faba0a6ce4e48e`: <https://huggingface.co/TelegramMessenger/TinyASR/tree/688bb321efd4609a4ff1378647faba0a6ce4e48e>
- Pinned runtime list: <https://huggingface.co/TelegramMessenger/TinyASR/resolve/688bb321efd4609a4ff1378647faba0a6ce4e48e/models.json>
- Integration contract: <https://huggingface.co/TelegramMessenger/TinyASR/blob/688bb321efd4609a4ff1378647faba0a6ce4e48e/INTEGRATION.md>
- Rust library, C headers, and WebAssembly runtime at commit `82df8aaa266baacd80f54f80459028dd24e55b31`: <https://github.com/dkaraush/tinyasr/tree/82df8aaa266baacd80f54f80459028dd24e55b31>
- C API headers: `include/tinyasr.h` and `include/tinylid.h` at that commit.
- Model card benchmark: <https://dkaraush.github.io/tinyasr/benchmark.html>
- License: Apache License 2.0 in the model repository and Rust repository. Silero VAD is MIT.

## What upstream provides

TinyASR is a Rust speech-recognition runtime plus quantized INT4 Zipformer and Zapformer models. It is independent from Whisper, CTranslate2, Phonon, and MLX. It runs on CPU SIMD kernels and does not use Metal or CUDA.

The pinned `models.json` is the runtime compatibility authority. It contains:

- 37 downloadable speech packs ending in `.tzf.gz`.
- 94 exact recognition language codes across those packs.
- 74 base language families when regional, script, and dialect variants are grouped.
- 3 runtime helper files: `silero_vad.onnx.gz`, `tinylid.bin.gz`, and `tinypar.tpar.gz`.

The repository also contains `models/en-fa.tzf.gz`, but neither the Hugging Face nor GitHub `models.json` at the pinned commits lists it. Upstream's integration guide says to resolve usable models from `models.json` only, so Ground Control will not present that unlisted file as an active pack.

The `checkpoints/float32` files are training and fine-tuning checkpoints, not CPU runtime models. Ground Control will not list them in the inference catalog.

The feature matrix in upstream documentation currently claims 75 languages. The count depends on whether regional and script variants are counted separately. Ground Control must describe the catalog from its pinned data instead of hardcoding the marketing count: 37 packs, 94 recognition codes, and 74 grouped language families.

### Runtime packs in the pinned `models.json`

| Pack                | Language codes                                                                                                   |
| ------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `en-ru-uk`          | `en`, `ru`, `uk`                                                                                                 |
| `en-es-it-pt`       | `es`, `it`, `pt`                                                                                                 |
| `fr-de`             | `fr`, `de`                                                                                                       |
| `pl-cs-sk`          | `pl`, `cs`, `sk`                                                                                                 |
| `nl-sv-no-da-is-af` | `nl`, `sv`, `no-Bokmål`, `no-Nynorsk`, `da`, `is`, `af`                                                          |
| `ro-sq`             | `ro`, `sq`                                                                                                       |
| `hu-fi-et`          | `hu`, `fi`, `et`                                                                                                 |
| `el`                | `el`                                                                                                             |
| `bg-sr-hr-bs-sl-mk` | `bg`, `sr`, `sr-Latn`, `hr`, `bs`, `sl`, `mk`                                                                    |
| `be`                | `be`                                                                                                             |
| `lt-lv`             | `lt`, `lv`                                                                                                       |
| `hi-mr-ur`          | `hi`, `hi-Deva`, `mr`, `mr-Deva`, `ur`                                                                           |
| `bn`                | `bn`                                                                                                             |
| `gu-bn-pa-si-or-as` | `gu`, `pa`, `si`, `or`, `as`                                                                                     |
| `ta-te-kn-ml`       | `ta`, `te`, `kn`, `ml`                                                                                           |
| `zh`                | `zh-Hans`, `zh-Hant`                                                                                             |
| `ja`                | `ja`, `ja-Hira`, `ja-Kana`                                                                                       |
| `yue`               | `yue`                                                                                                            |
| `ko`                | `ko`                                                                                                             |
| `ar`                | `ar`, `ar-EG`, `ar-Levantine`, `ar-Gulf`, `ar-IQ`, `ar-MA`, `ar-DZ`, `ar-TN`, `ar-LY`, `ar-SD`, `ar-YE`, `ar-MR` |
| `fa`                | `fa`                                                                                                             |
| `am`                | `am`                                                                                                             |
| `ku`                | `ku-Kurmanji`, `ku-Sorani`                                                                                       |
| `he`                | `he`                                                                                                             |
| `id-ms`             | `id`, `ms`                                                                                                       |
| `vi`                | `vi`                                                                                                             |
| `th-lo`             | `th`, `lo`                                                                                                       |
| `my`                | `my`                                                                                                             |
| `en-km`             | `km`                                                                                                             |
| `tr-az`             | `tr`, `az`                                                                                                       |
| `uz`                | `uz-Latn`, `uz-Latin-Russian`, `uz-Cyrl`                                                                         |
| `kk-ky`             | `kk`, `ky`                                                                                                       |
| `tg`                | `tg`                                                                                                             |
| `tk`                | `tk`                                                                                                             |
| `mn`                | `mn`                                                                                                             |
| `tt-ba`             | `tt`, `ba`                                                                                                       |
| `ka-hy`             | `ka`, `hy`                                                                                                       |

Pack names do not always imply every language code in the filename. For example, the pinned `en-es-it-pt` entry lists `es`, `it`, and `pt`, while `en-km` lists only `km`. Ground Control must use the `languages` array from `models.json`, never parse the filename.

## Runtime contract

- `tinyasr_version()` is `10` at the pinned source commit.
- Audio is mono float32 at 16 kHz in `[-1, 1]`.
- Recognition takes exactly one language code. The runtime never guesses from a list.
- `tinylid_detect` may choose one candidate language before recognition. For a finished recording, the integration guide recommends accepting a detection from probability `0.4` upward and otherwise keeping the fallback language.
- `silero_vad.onnx` is required by `tinyasr_load` and is also used by tinylid.
- `tinypar.tpar` is optional and adds paragraph and line-break formatting for long text.
- `tinyasr_file_*` performs the higher-accuracy full-context pass over a finished recording. `tinyasr_session_*` is for live streaming and is not needed by Ground Control's release-to-paste path.
- The model uses roughly 120 MiB of RAM while loaded.
- Upstream labels it as fully local, CPU-only inference with punctuation, capitalization, and word timestamps.

The upstream C API returns JSON word arrays owned by the active native object. Each word has `text`, `start`, `end`, and optional `join`. `join: true` means concatenate without inserting a space, which is required for scripts such as Chinese and Khmer.

## Native build finding

The upstream Cargo manifest exposes `rlib` and `staticlib` crate types. Ground Control needs a dynamic library for a small Python worker using `ctypes`. Adding `cdylib` to the pinned crate's `crate-type` list builds a 1.1 MB `libtinyasr.dylib` with all required C symbols exported, including `tinyasr_version`, `tinyasr_load_file`, `tinyasr_file_*`, `tinyasr_set_threads`, `tinylid_load`, `tinylid_set_vad`, and `tinylid_detect`.

This keeps the main Python sidecar free of native TinyASR code. Inference and any native abort stay inside an isolated worker process, matching the existing Phonon and Voice isolation model.

## Local prototype measurement

Measured on the 8 GB Apple M1 development Mac with the pinned `en-ru-uk` pack and the existing 5-second English fixture:

| Step                                          |                                                       Measured result |
| --------------------------------------------- | --------------------------------------------------------------------: |
| Native model load, including helper files     |                                                                0.19 s |
| tinylid language detection                    |                           23 ms, returned `en` with probability 0.685 |
| Full-context transcription of 4.59 s of audio |                                                                 41 ms |
| Transcript                                    | `Please send a quarterly report to the team before Friday afternoon.` |

These numbers are a prototype result, not a shipped performance promise. Re-measure through the frozen worker and installed app during release verification.

## Integration decisions

1. Keep Phonon 2.5 English as the only default onboarding model. TinyASR packs are optional, user-selected downloads.
2. Add a first-class `tinyasr` model type, engine, speech client, isolated worker, and UI provider group.
3. Vendor the pinned Rust source and Apache-2.0 license under `native/tinyasr`. The only local source change is adding `cdylib` to the crate types.
4. Download the 37 active packs from the pinned Hugging Face revision. Each pack directory stores four checksum-verified gzip files: the pack, Silero VAD, tinylid, and tinypar.
5. Decompress into a temporary directory while loading and delete the temporary files after native loading. Installed storage stays about 37 to 46 MB per pack.
6. Run TinyASR in its own PyInstaller worker and reuse the framed worker protocol with additive language fields.
7. Accept custom TinyASR imports as a folder with one `.tzf` or `.tzf.gz` pack plus `silero_vad.onnx` or `silero_vad.onnx.gz`; tinylid and tinypar are optional.
8. Use the catalog language list for explicit language selection. When the user selects Auto and tinylid is present, detect from the complete recording once and accept the result only at probability 0.4 or higher.
