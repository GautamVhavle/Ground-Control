import { ArrowUpRight, CalendarDays, Check, GitCommitHorizontal } from "lucide-react";

import { APP_VERSION, LINKS } from "../../lib/constants";
import { PageHero, RESOURCE_CARD, ResourceShell, TextLink } from "./ResourceShell";

interface Release {
  version: string;
  date: string;
  title: string;
  summary: string;
  changes: readonly string[];
  tags: readonly string[];
}

const RELEASES: readonly Release[] = [
  {
    version: "1.8.1",
    date: "January 2, 2027",
    title: "Connected means connected",
    summary:
      "OpenCode Go verifies keys and selected models before enabling, and onboarding presents every speech provider in one clear list.",
    changes: [
      "OpenCode Go now requires an API key and a live-catalog model before fetching models, saving credentials or enabling the provider.",
      "Saving credentials runs the real connection check and reports authentication failures immediately instead of claiming success.",
      "OpenAI-compatible and Azure providers now reject invalid credentials instead of showing Connected.",
      "Onboarding keeps Phonon 2.5 English as the only automatic download while showing Fermion Research, Telegram TinyASR and OpenAI Whisper models with provider logos.",
    ],
    tags: ["Providers", "OpenCode Go", "Onboarding", "Reliability"],
  },
  {
    version: "1.8.0",
    date: "January 1, 2027",
    title: "TinyASR arrives with a faster model shelf",
    summary:
      "Telegram TinyASR joins as a dedicated CPU speech engine with 37 on-demand packs, and Models becomes a clear multi-engine dashboard.",
    changes: [
      "Added the Apache-2.0 TinyASR Rust SIMD engine in an isolated native worker, with 37 checksum-pinned packs across 74 language families.",
      "Rebuilt Models around engine readiness, tasks, providers, language families, hardware, status and size sorting while keeping Phonon 2.5 English as the onboarding default.",
      "Added per-pack language controls, automatic language detection, collapsible Telegram packs and one-pack TinyASR custom imports that link files in place.",
      "Kept every speech pack and helper out of the installer. Each TinyASR download stays on demand and is verified with SHA-256 before use.",
    ],
    tags: ["Models", "TinyASR", "CPU", "macOS"],
  },
  {
    version: "1.7.0",
    date: "December 31, 2026",
    title: "The full local model shelf",
    summary:
      "Fourteen verified Phonon and Whisper transcription models, original provider marks, and custom imports that work across every supported layout.",
    changes: [
      "Models now spans seven Phonon and seven Whisper choices, including Phonon 2.5 Multilingual, Phonon Nano, Phonon-1 builds, Whisper Medium, Distil Large v3, Large v3 Turbo, and Large v3.",
      "Every download is pinned to an official repository revision with verified SHA-256 digests and clear RAM and disk guidance before download.",
      "Original Fermion Research and OpenAI Whisper marks now identify the providers across the Models catalog.",
      "Custom Phonon and Whisper imports link in place, resolve safe ID collisions, and load arbitrary directory names with the exact runtime profile.",
    ],
    tags: ["Models", "Phonon", "Whisper", "macOS"],
  },
  {
    version: "1.6.0",
    date: "December 31, 2026",
    title: "Steadier capture, longer polish, lower latency",
    summary:
      "Capture recovers from stalled audio callbacks, Cloud Polish scales to long dictations, and idle and Voice Agent latency are reduced.",
    changes: [
      "Stalled PortAudio callbacks now restart the input stream without losing already captured speech.",
      "Cloud Polish uses strict system-role editing, scales its deadline and token budget with transcript length, and reports rejection reasons.",
      "Idle speech keepalive runs every three minutes and Voice Agent spoken replies disable hidden reasoning for faster first audio.",
      "Restored and expanded the browser E2E suite with CI coverage, dependency audits, and safer local build cleanup.",
    ],
    tags: ["Reliability", "Latency", "Cloud Polish", "macOS"],
  },
  {
    version: "1.5.0",
    date: "December 31, 2026",
    title: "Steadier, faster, more natural",
    summary:
      "Full-screen visibility is reliable, Voice Agent speech follows complete sentences, Cloud Polish has a strict wait budget, and Default cleanup protects meaning.",
    changes: [
      "Fixed full-screen and Space changes with main-thread AppKit refreshes and status-level overlay behavior.",
      "Cloud polish uses a compact prompt, a 4 second deadline, a warmed connection, and immediate raw-text fallback.",
      "Default polish preserves word choice, order, and negation while allowing clear spelling, filler, and self-correction edits.",
      "Voice Agent now synthesizes complete sentences, with explicit progress stages and a dedicated About destination.",
      "Added an in-browser Phonon-2 demo, expanded documentation, and refreshed the public site.",
    ],
    tags: ["Reliability", "Latency", "Voice", "macOS"],
  },
  {
    version: "1.4.0",
    date: "December 31, 2026",
    title: "A calmer conversation workspace",
    summary:
      "Voice Agent becomes a complete conversation surface, both macOS shortcuts can be used together, and Cloud Polish joins local engines.",
    changes: [
      "A chat-style Voice Agent workspace with loading, listening, speaking, error, and stopped states.",
      "Hold Option for dictation and Option+Space for Voice Agent, even in the same work session.",
      "Cloud LLM polish alongside local Qwen and eligible Apple Foundation Models.",
      "More faithful polish, wake-aware model warm-up, and clearer Voice Agent controls.",
    ],
    tags: ["Voice Agent", "Polish", "macOS"],
  },
  {
    version: "1.3.3",
    date: "December 30, 2026",
    title: "Corrections that keep your meaning",
    summary:
      "Temporal self-corrections now resolve to the sentence the speaker intended, including valid short edits.",
    changes: [
      "Added focused temporal repair examples for changes in either direction.",
      "Kept concise spoken corrections that previously failed the length validator.",
      "Verified the behavior with the real Qwen2.5 1.5B model.",
    ],
    tags: ["Local Polish", "Quality"],
  },
  {
    version: "1.3.2",
    date: "December 30, 2026",
    title: "Every transformation runs on the model you chose",
    summary:
      "Default, Professional, Friendly, Casual, and Technical now all use model-backed polish with stricter fidelity checks.",
    changes: [
      "Qwen2.5 1.5B is the recommended local polish model, with 0.5B available as a lighter option.",
      "Model output is checked for invented numbers, runaway text, placeholders, and lost facts.",
      "Rejected replies fall back to the raw transcript instead of an unreviewed rewrite.",
    ],
    tags: ["Local Polish", "Qwen", "Safety"],
  },
  {
    version: "1.3.1",
    date: "December 30, 2026",
    title: "Longer holds, fewer capture stalls",
    summary:
      "A more reliable native audio path with fresh streams for every hold and clearer diagnostics.",
    changes: [
      "Fresh native streams, serialized start/stop/cancel work, and safer device recovery.",
      "Default capture now uses the microphone's native 48 kHz rate.",
      "Capture logs separate raw audio time, wall time, and post-VAD speech time.",
    ],
    tags: ["Audio", "Dictation", "Reliability"],
  },
  {
    version: "1.3.0",
    date: "December 30, 2026",
    title: "A more native Mac",
    summary:
      "Production updates, optional Apple polish, and a responsive borderless voice meter arrive together.",
    changes: [
      "Verified background updates with a pre-update data snapshot and one-click restart.",
      "Apple Foundation Models support on eligible macOS 26 Macs with Qwen fallback.",
      "A compact macOS interface and more reliable paste and voice-meter behavior.",
    ],
    tags: ["Updates", "Apple Silicon", "Interface"],
  },
  {
    version: "1.2.0",
    date: "November 2, 2026",
    title: "Ground Control finds its voice",
    summary:
      "The public macOS release adds the Ground Control identity, by-reference model imports, and a spoken Voice Agent.",
    changes: [
      "A new Ground Control name, face mark, menu-bar identity, and guide.",
      "On-demand Phonon, Whisper, Local Polish, llama.cpp, and Kokoro model downloads.",
      "Native macOS dictation with clipboard restore and an optional spoken answer mode.",
    ],
    tags: ["Release", "Voice Agent", "macOS"],
  },
] as const;

/** Public release history with the latest changes made scannable. */
export function ChangelogPage() {
  const latest = RELEASES[0];

  return (
    <ResourceShell>
      <PageHero
        eyebrow={`Changelog · Current version ${APP_VERSION}`}
        title={
          <>
            Built in the open.{" "}
            <span className="editorial-italic font-normal text-accent">Shipped in daylight.</span>
          </>
        }
        subtitle="Every release is a public checkpoint for the app, the local engine, and the way they feel together. This is the short version. The repository keeps the complete record."
      >
        <TextLink href={LINKS.changelog}>Read the complete CHANGELOG on GitHub</TextLink>
      </PageHero>

      <div className="mx-auto max-w-7xl px-5 py-16 sm:px-7 sm:py-20">
        <article className="relative overflow-hidden rounded-[2rem] border border-accent/15 bg-[#eaf2ff] p-6 shadow-[0_34px_80px_-58px_rgba(21,94,239,0.55)] sm:p-10">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -right-24 -top-30 h-80 w-80 rounded-full border border-accent/10"
          />
          <div className="relative grid gap-10 lg:grid-cols-[0.65fr_1.35fr]">
            <div>
              <span className="inline-flex items-center gap-2 rounded-full bg-accent px-3 py-1.5 font-mono text-[9px] font-semibold uppercase tracking-[0.14em] text-white">
                <GitCommitHorizontal className="h-3.5 w-3.5" aria-hidden="true" /> Latest release
              </span>
              <p className="mt-8 font-display text-7xl font-semibold tracking-[-0.07em] text-ink sm:text-8xl">
                {latest.version}
              </p>
              <p className="mt-3 flex items-center gap-2 text-sm text-zinc-600">
                <CalendarDays className="h-4 w-4 text-accent" aria-hidden="true" />
                {latest.date}
              </p>
              <a
                href={`${LINKS.releases}/tag/v${latest.version}`}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-7 inline-flex items-center gap-1.5 text-sm font-semibold text-accent hover:text-ink"
              >
                Open this release <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
              </a>
            </div>

            <div>
              <h2 className="font-display text-4xl font-semibold leading-[0.98] tracking-[-0.05em] text-ink sm:text-5xl">
                {latest.title}
              </h2>
              <p className="mt-4 max-w-2xl text-base leading-7 text-zinc-600">{latest.summary}</p>
              <ul className="mt-7 grid gap-3 sm:grid-cols-2">
                {latest.changes.map((change) => (
                  <li
                    key={change}
                    className="flex items-start gap-3 rounded-[1.1rem] border border-white/90 bg-white/68 p-4 text-sm leading-6 text-zinc-700"
                  >
                    <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-accent text-white">
                      <Check className="h-3 w-3" aria-hidden="true" />
                    </span>
                    {change}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </article>

        <div className="mt-20 grid gap-10 lg:grid-cols-[15rem_minmax(0,1fr)] lg:gap-20">
          <div>
            <p className="font-mono text-[10px] font-medium uppercase tracking-[0.18em] text-accent">
              Earlier releases
            </p>
            <h2 className="mt-3 font-display text-3xl font-semibold leading-tight tracking-[-0.045em] text-ink">
              The path here.
            </h2>
            <p className="mt-3 text-sm leading-6 text-zinc-600">
              Ground Control follows semantic versioning and documents notable changes with each
              public release.
            </p>
          </div>

          <ol className="relative border-l border-line pl-6 sm:pl-8">
            {RELEASES.slice(1).map((release) => (
              <li key={release.version} className="relative pb-12 last:pb-0">
                <span className="absolute -left-[1.9rem] top-1 flex h-3 w-3 items-center justify-center rounded-full border-2 border-paper bg-accent sm:-left-[2.4rem]" />
                <div className={RESOURCE_CARD}>
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <span className="font-display text-2xl font-semibold tracking-[-0.04em] text-ink">
                        v{release.version}
                      </span>
                      <span className="h-4 w-px bg-line" aria-hidden="true" />
                      <span className="text-xs text-zinc-500">{release.date}</span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {release.tags.map((tag) => (
                        <span
                          key={tag}
                          className="rounded-full border border-line bg-paper px-2.5 py-1 font-mono text-[8px] uppercase tracking-[0.1em] text-zinc-500"
                        >
                          {tag}
                        </span>
                      ))}
                    </div>
                  </div>
                  <h3 className="mt-5 text-xl font-semibold tracking-[-0.03em] text-ink">
                    {release.title}
                  </h3>
                  <p className="mt-2 text-sm leading-6 text-zinc-600">{release.summary}</p>
                  <ul className="mt-5 space-y-2">
                    {release.changes.map((change) => (
                      <li key={change} className="flex gap-2.5 text-sm leading-6 text-zinc-600">
                        <span
                          className="mt-2.5 h-1 w-1 shrink-0 rounded-full bg-accent"
                          aria-hidden="true"
                        />
                        {change}
                      </li>
                    ))}
                  </ul>
                </div>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </ResourceShell>
  );
}
