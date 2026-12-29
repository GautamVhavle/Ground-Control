# Detta, Gluon-2 and Local Polish Research

Date: 2026-12-29  
Sources: official Detta site (https://trydetta.com/), changelog (https://trydetta.com/changelog/), release v1.1.5 notes, the installed Detta 1.1.5 macOS app (read-only UI inspection), Hugging Face API, and local benchmarks.

## 1. What Detta does

Detta is Fermion Research's free, on-device dictation app for Mac. From its public site and `llms.txt`:

- Hold **Option** (⌥), talk, release, and clean text lands in any app.
- Recognition runs on the Mac's Neural Engine with Fermion's Phonon-2.5 model (English-only model listed in Settings at about 505 MB on disk; multilingual Phonon-2.5 for 25 languages).
- Dictation lands in under 100 ms with polish off and about 300 ms with polish on.
- Cleanup removes fillers, repeated words, false starts, keeps mid-sentence corrections, and tidies numbers, dates and times.
- The app requires Google sign-in (90 days) and shares recordings by default for model training, with an opt-out in Settings › Sharing. Ground Control does not require either.

## 2. Gluon-2 - what it is and whether it is public

Detta's installed Settings screen (v1.1.5) shows a **Polish** section and a **Models** card:

- **Polish** (Beta): "Clean up my dictations - Removes fillers and repeated words." Help text: "A small model on this Mac removes fillers, repeated words and self-corrections after you finish speaking. Off, your words land exactly as heard."
- **Models**:
  - *Phonon-2.5-English* - "The English-only speech model, the most accurate for English."
  - *Gluon-2* - "A tiny polish model that cleans up your dictation instantly."
  - "Both run entirely on this Mac."
- The Detta 1.1.5 release note says: "Fixed: the Use button on the Gluon-2 card in Settings › Models now turns polish on."

### Is Gluon-2 open source?

No public Gluon-2 weights or license were found as of 2026-12-29:

- Hugging Face model search for `gluon` returns only `timm/*.gluon_in1k` computer-vision backbones (MXNet Gluon framework), not an LLM.
- Hugging Face author listing for `FermionResearch` includes Phonon-1/2/2.5, Neutrino, QwenLinux and Qwen3.5 variants; there is no Gluon-2 entry.
- The GitHub `fermionresearch` organisation API returned 404; the public `fermionresearch/detta-releases` repository only publishes signed DMG releases and release notes.
- Detta's public site and `llms.txt` do not mention Gluon-2.

Conclusion: Gluon-2 appears to be Fermion Research's internal, on-device polish model bundled/controlled inside Detta. It is not a publicly downloadable Hugging Face model. We therefore should not copy or claim to ship Gluon-2. Ground Control Local Polish uses a permissively licensed open alternative.

## 3. Detta design philosophy and colours

The installed app and official assets show a deliberately restrained, warm-minimal interface:

- **Surfaces**: near-black charcoal `#0A0A0A` / `#121212` app background; cards `#1B1B1B` with a 1 px `#2A2A2A` border and 12–16 px radii.
- **Typography**: SF Pro / system sans for UI (large semibold white headings), a display serif for the Home hero, generous letter spacing, one accent per section.
- **Accents**: mostly monochrome white/grey controls. Lime `#C9EC5C` is the brand signal in the website OG card and icon; blue `#0A84FF` is used for links on the marketing site; coral `#FF5F57` for destructive/sign-out actions.
- **Illustration**: warm oil-painted still life/landscapes as fixed hero banners, kept behind content and dimmed; the functional UI stays neutral.
- **Controls**: segmented pill selectors (dark `#2E2E2E` track, lighter selected pill), white switches with black knobs, thin dividers, compact labels with small helper text below.
- **Dictation pill**: black capsule, soft white glow, simple white equaliser bars; the website offers a "Spinning mark" or "Waveform" (seven bars) style. Ground Control uses **five bars** per the user's request.
- **Information architecture**: sidebar with plain icon + label rows (Home, History, Transcribe, Quick Notes, Insights, Dictionary), a bottom primary action, then Settings/About. Settings is one scrolling page of compact grouped cards instead of many tabs.

### What we adopted in Ground Control

- Near-black neutral glass shell and panels instead of saturated blue/cyan gradients.
- White five-bar voice meter with soft glow; lime `#C9EC5C` signals recording/live/POLISH on states.
- Thin white-alpha borders, calmer grey secondary text, lime primary buttons/switches.
- One compact **Smart Corrections** card on Transformations, a **Local Polish** section on Models, and a single Dashboard status control. No new top-level clutter.
- Kept the pixel-glass Ground Control logo and Silkscreen wordmark for brand identity, plus our optional remote-LLM, Voice Agent, translation and history features.

## 4. Screenshots captured

- `docs/research/assets/detta/detta-app-settings-polish.png` - Detta 1.1.5 Settings › Polish and Models cards (Phonon-2.5-English and Gluon-2).
- `docs/research/assets/detta/detta-app-settings-scroll1.png` - Detta Language and Text style cards.
- `docs/research/assets/detta/detta-og.png` - official Open Graph hero: black pill with white bars, lime book on a landscape.
- `docs/research/assets/detta/site/pill-01-rest.webp`, `pill-10-locked-loud.webp` - official rest/locked dictation pill assets.
- `docs/research/assets/detta/site/band-home-1536.webp` - official painterly hero background.

Screenshots that exposed the user's personal dictation history or account email were deleted and are not part of the repository.

## 5. Candidate open models benchmarked (Apple M1, 8 GB)

All GGUFs ran through the bundled `llama-cpp-python 0.3.38`; the MLX candidates ran through `mlx_lm 0.32.2`, which is already bundled in the Phonon worker. Sizes are pinned Hugging Face file sizes.

| Model / runtime | License | Size | Load / warm behaviour | Verdict |
| --- | --- | --- | --- | --- |
| Qwen2.5-0.5B-Instruct Q4_K_M, llama.cpp CPU | Apache-2.0 | 491 MB | ~1.2 s warm load; 0.14–0.45 s per cleanup | Very fast but weak at tone rewriting and self-corrections. GGUF used on Windows only now. |
| **Qwen2.5-0.5B-Instruct 4-bit, MLX** | Apache-2.0 | 288 MB | **~1.8 s load; 0.25–0.42 s warm tone rewrite** | With compact one-shot prompts, all four tone modes keep facts and produce valid rewrites; **default on Apple Silicon**. |
| Qwen2.5-1.5B-Instruct Q4_K_M, llama.cpp CPU/Metal | Apache-2.0 | 1.117 GB | 1–7 s load; 0.5–1.1 s per sentence | Good quality but too slow to feel instant. GGUF kept for Windows. |
| Qwen2.5-1.5B-Instruct 4-bit, MLX | Apache-2.0 | 878 MB | 0.89–1.0 s load; 0.39–0.53 s per sentence at best; 0.9 s observed under normal app load | Higher quality, larger and slower; kept as the optional **Balanced** download. |
| Qwen3-0.6B 4-bit, MLX, thinking off | Apache-2.0 | 335 MB (snapshot 347 MB) | 0.72 s load; 0.19–0.26 s per sentence | Fast but mostly copied text and missed tone changes; not selected. |
| SmolLM2-360M-Instruct Q8_0, llama.cpp | Apache-2.0 | 386 MB | 2.5 s load; 0.36–0.8 s | Misinterpreted friendly tone and left fillers; not selected. |
| Qwen3-0.6B Q8_0, llama.cpp | Apache-2.0 | 639 MB | ~5 s load | `llama-cpp-python 0.3.38` lacks `chat_template_kwargs`; `/no_think` still emitted a think block and dropped content. |
| T5-base grammar correction GGUF | base Apache-2.0, quant repo unlabelled | 197 MB | Crashed `llama.cpp`: `llama_encode must be called first` | Encoder-decoder T5 is unsupported by the Llama Python API. |
| Qwen2.5-3B-Instruct Q4_K_M | Qwen Research licence (`other`) | 2.1 GB | Not benchmarked | Avoided for licence and size. |

### Final architecture

- **Apple Silicon:** the MLX snapshot loads inside the already-bundled Phonon worker via a new framed `polish` op. There is no second inference runtime, no `llama.cpp` import on the Mac path, and no app-size growth from adding Local Polish. The worker warm-up finishes after Phonon becomes ready (~5–6 s after launch in the background); health and the UI are available in under a second.
- **Windows:** the same catalog IDs resolve to official Qwen2.5 GGUF Q4_K_M files run through `llama-cpp-python`.
- **Latency:** Default cleanup is deterministic and adds <5 ms (measured 1–4 ms in the installed sidecar). Tone modes use the 0.5B MLX model and measured 252 ms (Professional), 418 ms (Friendly), 298 ms (Casual), and 415 ms (Technical) warm on M1. The 1.5B alternative measured 0.9–4.1 s and is no longer the default.
- **Memory:** the default 0.5B MLX model is 275 MB on disk and far lighter than the 838 MB 1.5B alternative. The model only loads when a tone mode is used; Default never wakes it.
- **Output safety:** a conservative deterministic pass resolves clear spoken self-corrections (`to John, no wait, to Sarah`; `3 pm, no wait, 4 pm`; `Tuesday, no wait, Wednesday`) before the model runs, and a sanitizer strips labels/preamble/quotes, normalizes default-mode leading fillers and punctuation, and rejects empty or runaway output so the raw transcript is used instead.

## 6. Official on-demand download links

Nothing is bundled in the Ground Control installer or DMG. The catalog pins each file by revision, size and SHA-256. Apple Silicon downloads the MLX snapshot; Windows downloads the GGUF.

### Apple Silicon optional Balanced - Qwen2.5 1.5B Instruct 4-bit MLX (`mlx-community/Qwen2.5-1.5B-Instruct-4bit`)

- Repository: https://huggingface.co/mlx-community/Qwen2.5-1.5B-Instruct-4bit
- Revision: `8b403126fc14f14cfc99bb4cfa72ecbc129ea677`
- Total: **878,497,944 bytes (838 MB)**, Apache-2.0
- Files (name - bytes - SHA-256):
  - `added_tokens.json` - 605 - `58b54bbe36fc752f79a24a271ef66a0a0830054b4dfad94bde757d851968060b`
  - `config.json` - 784 - `636d3e2a15e8914b8cf82b05cc2288a811f9bd93c3bf1afc00cab701a70b47c0`
  - `model.safetensors` - 868,628,559 - `0979f33d1bc58afcf696d13f57977644e7b11a6f0eec3e631d8e9463d18c0717`
  - `model.safetensors.index.json` - 51,569 - `6b98634d5044f0e2ad45228a374f8445904e571f1082392d08a6ce54f5d517ca`
  - `special_tokens_map.json` - 613 - `76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd`
  - `tokenizer.json` - 7,031,673 - `a8506e7111b80c6d8635951a02eab0f4e1a8e4e5772da83846579e97b16f61bf`
  - `tokenizer_config.json` - 7,308 - `f7c61e32b7a17d19bf8e7037dcb74079a833e53ea9801f24008cac68458f03b7`
  - `vocab.json` - 2,776,833 - `ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910`
- Direct URL pattern: `https://huggingface.co/mlx-community/Qwen2.5-1.5B-Instruct-4bit/resolve/8b403126fc14f14cfc99bb4cfa72ecbc129ea677/<file>`

### Apple Silicon default - Qwen2.5 0.5B Instruct 4-bit MLX (`mlx-community/Qwen2.5-0.5B-Instruct-4bit`)

- Repository: https://huggingface.co/mlx-community/Qwen2.5-0.5B-Instruct-4bit
- Revision: `a5339a4131f135d0fdc6a5c8b5bbed2753bbe0f3`
- Total: **287,926,944 bytes (275 MB)**, Apache-2.0
- Same eight file names as above; differing hashes:
  - `config.json` - 783 - `b045e57ea90b8f1b35f89f954b176a5c1faa02bd0af2c89bcec191239d66cef4`
  - `model.safetensors` - 278,064,920 - `ddffab9cbc7bf6dde941c6724841eeca8981fcfa81ca20ff8efff1396326d153`
  - `model.safetensors.index.json` - 44,209 - `54001cb4c11197119c206dde28e7be08e5872aab6c6d271aed339ec77e84f870`
  - `added_tokens.json`, `special_tokens_map.json`, `tokenizer.json`, `tokenizer_config.json`, `vocab.json` use the same hashes as the 1.5B snapshot above.

### Windows - Qwen2.5 GGUF (Q4_K_M, Apache-2.0)

- Default: `Qwen/Qwen2.5-1.5B-Instruct-GGUF`, revision `91cad51170dc346986eccefdc2dd33a9da36ead9`, file `qwen2.5-1.5b-instruct-q4_k_m.gguf`, 1,117,320,736 bytes, SHA-256 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`. URL: https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf
- Default on Windows too: `Qwen/Qwen2.5-0.5B-Instruct-GGUF`, revision `9217f5db79a29953eb74d5343926648285ec7e67`, file `qwen2.5-0.5b-instruct-q4_k_m.gguf`, 491,400,032 bytes, SHA-256 `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`. URL: https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf

### Alternatives not listed in-app (to keep the picker minimal)

- Higher-precision GGUF on Windows: Qwen2.5 1.5B Instruct Q8_0 from the official Qwen repository, revision `91cad51170dc346986eccefdc2dd33a9da36ead9`, 1,894,532,128 bytes, SHA-256 `d7efb072e7724d25048a4fda0a3e10b04bdef5d06b1403a1c93bd9f1240a63c8` - about 2 GB weights and slower.
- Qwen2.5-3B was rejected because its licence is the Qwen Research licence rather than Apache-2.0, and it is much heavier.
