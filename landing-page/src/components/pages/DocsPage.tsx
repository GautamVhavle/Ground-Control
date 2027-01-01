import { ArrowRight, ArrowUpRight, BookOpen, Box, Download, Terminal } from "lucide-react";

import { LINKS } from "../../lib/constants";
import { PageHero, RESOURCE_CARD, ResourceShell, TextLink } from "./ResourceShell";

const GUIDE_LINKS = [
  {
    title: "Quick start",
    href: "#quick-start",
    description: "Install, choose a microphone, and dictate your first sentence.",
  },
  {
    title: "Everyday modes",
    href: "#modes",
    description: "Understand dictation, Local Polish, translation, Ask AI, and Voice Agent.",
  },
  {
    title: "Models & privacy",
    href: "#models",
    description: "See what runs on device and what changes when you connect a provider.",
  },
  {
    title: "Build from source",
    href: "#source",
    description: "Set up the desktop app, Python engine, and local verification workflow.",
  },
] as const;

const REFERENCE_DOCS = [
  {
    title: "Architecture",
    file: "docs/ARCHITECTURE.md",
    description: "Desktop, sidecar, workers, storage, and the release-to-paste path.",
  },
  {
    title: "Development",
    file: "docs/DEVELOPMENT.md",
    description: "Build requirements, local setup, and the inner development loop.",
  },
  {
    title: "API reference",
    file: "docs/API.md",
    description: "HTTP routes shared by the interface and the local Python engine.",
  },
  {
    title: "Testing",
    file: "docs/TESTING.md",
    description: "Unit, integration, desktop, and release verification strategy.",
  },
  {
    title: "macOS guide",
    file: "docs/MACOS.md",
    description: "Permissions, native pieces, packaging, and Apple-platform notes.",
  },
  {
    title: "Security",
    file: "SECURITY.md",
    description: "How to report a vulnerability and how local data is protected.",
  },
] as const;

function SectionLabel({ children }: { children: string }) {
  return (
    <p className="font-mono text-[10px] font-medium uppercase tracking-[0.18em] text-accent">
      {children}
    </p>
  );
}

function CodeBlock({ children }: { children: string }) {
  return (
    <div className="overflow-hidden rounded-[1.25rem] border border-white/10 bg-[#111722] shadow-[0_24px_60px_-34px_rgba(16,20,27,0.85)]">
      <div className="flex items-center justify-between border-b border-white/10 px-4 py-3">
        <span className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.15em] text-white/45">
          <Terminal className="h-3.5 w-3.5 text-[#7fb2ff]" aria-hidden="true" />
          Terminal
        </span>
        <span className="flex gap-1.5" aria-hidden="true">
          <span className="h-2 w-2 rounded-full bg-white/15" />
          <span className="h-2 w-2 rounded-full bg-white/15" />
          <span className="h-2 w-2 rounded-full bg-[#7fb2ff]" />
        </span>
      </div>
      <pre className="overflow-x-auto p-5 font-mono text-[12px] leading-6 text-[#dfe8f8] sm:text-[13px]">
        <code>{children}</code>
      </pre>
    </div>
  );
}

/** Product and contributor documentation landing page. */
export function DocsPage() {
  return (
    <ResourceShell>
      <PageHero
        eyebrow="Documentation · Start here"
        title={
          <>
            From first hold to your own{" "}
            <span className="editorial-italic font-normal text-accent">stack.</span>
          </>
        }
        subtitle="Learn the everyday flow, understand where your words go, or open the hood and build Ground Control for yourself."
      >
        <div className="flex flex-wrap gap-3">
          <a
            href={LINKS.releases}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex h-11 items-center gap-2 rounded-full bg-ink px-5 text-sm font-semibold text-white transition-colors hover:bg-accent"
          >
            <Download className="h-4 w-4" aria-hidden="true" /> Download for Mac
          </a>
          <a
            href="#source"
            className="inline-flex h-11 items-center gap-2 rounded-full border border-line bg-white/70 px-5 text-sm font-semibold text-ink hover:bg-white"
          >
            <Terminal className="h-4 w-4 text-accent" aria-hidden="true" /> Build from source
          </a>
        </div>
      </PageHero>

      <div className="mx-auto grid max-w-7xl gap-12 px-5 py-16 sm:px-7 sm:py-20 lg:grid-cols-[15rem_minmax(0,1fr)] lg:gap-20">
        <aside className="lg:sticky lg:top-28 lg:self-start">
          <p className="mb-4 font-mono text-[10px] uppercase tracking-[0.18em] text-zinc-400">
            On this page
          </p>
          <nav aria-label="On this page" className="grid gap-1 sm:grid-cols-2 lg:grid-cols-1">
            {GUIDE_LINKS.map((link, index) => (
              <a
                key={link.href}
                href={link.href}
                className="group flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-zinc-600 transition-colors hover:bg-white hover:text-ink"
              >
                <span className="font-mono text-[9px] text-accent">0{index + 1}</span>
                {link.title}
                <ArrowRight
                  className="ml-auto h-3.5 w-3.5 opacity-0 transition-all group-hover:translate-x-0.5 group-hover:opacity-100"
                  aria-hidden="true"
                />
              </a>
            ))}
          </nav>
          <div className="mt-6 rounded-[1.25rem] border border-accent/15 bg-accent-soft p-4">
            <p className="text-sm font-semibold text-ink">Need a hand?</p>
            <p className="mt-1 text-xs leading-5 text-zinc-600">
              Search existing reports or open a focused issue with your macOS version and logs.
            </p>
            <div className="mt-3">
              <TextLink href={LINKS.issues}>Open an issue</TextLink>
            </div>
          </div>
        </aside>

        <div className="min-w-0 space-y-24">
          <section id="quick-start" className="scroll-mt-28">
            <SectionLabel>01 · Quick start</SectionLabel>
            <h2 className="mt-3 max-w-3xl font-display text-4xl font-semibold leading-[0.98] tracking-[-0.05em] text-ink sm:text-5xl">
              Three steps. Then just talk.
            </h2>
            <p className="mt-4 max-w-2xl leading-7 text-zinc-600">
              Ground Control lives in the menu bar. There is no dashboard to manage before your
              first sentence.
            </p>

            <ol className="mt-8 grid gap-3 md:grid-cols-3">
              {[
                ["01", "Install the DMG", "Move Ground Control into Applications and open it."],
                ["02", "Choose your microphone", "Onboarding downloads Phonon 2.5 English and verifies the archive locally."],
                ["03", "Hold Option and speak", "Release to transcribe, polish, paste, and restore your clipboard."],
              ].map(([number, title, body]) => (
                <li key={number} className={RESOURCE_CARD}>
                  <span className="font-mono text-[10px] font-medium tracking-[0.14em] text-accent">
                    {number}
                  </span>
                  <h3 className="mt-5 text-lg font-semibold tracking-[-0.025em] text-ink">
                    {title}
                  </h3>
                  <p className="mt-2 text-sm leading-6 text-zinc-600">{body}</p>
                </li>
              ))}
            </ol>

            <div className="mt-6 flex items-start gap-3 rounded-[1.25rem] border border-line bg-white/72 p-4">
              <BookOpen className="mt-0.5 h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
              <p className="text-sm leading-6 text-zinc-600">
                The installer includes compiled runtimes, not model weights. Every speech, polish,
                or voice model is downloaded only when you choose it and checked against a pinned
                SHA-256 digest.
              </p>
            </div>
          </section>

          <section id="modes" className="scroll-mt-28">
            <SectionLabel>02 · Everyday modes</SectionLabel>
            <h2 className="mt-3 max-w-3xl font-display text-4xl font-semibold leading-[0.98] tracking-[-0.05em] text-ink sm:text-5xl">
              One shortcut, a few useful intentions.
            </h2>
            <p className="mt-4 max-w-2xl leading-7 text-zinc-600">
              The mode changes the pipeline after speech recognition. The default flow stays small
              and fast when you only need clean text.
            </p>

            <div className="mt-8 overflow-hidden rounded-[1.5rem] border border-line bg-white/80">
              {[
                [
                  "Dictate",
                  "Phonon 2.5",
                  "Clean, corrected text pasted at your cursor with one trailing space.",
                ],
                [
                  "Polish",
                  "Local or cloud LLM",
                  "Default, Professional, Friendly, Casual, Technical, translation, or a custom prompt.",
                ],
                [
                  "Ask & listen",
                  "Selected provider + Kokoro",
                  "Ask AI returns text. Voice Agent keeps a conversation and speaks the answer on your Mac.",
                ],
              ].map(([name, engine, body], index) => (
                <div
                  key={name}
                  className={`grid gap-2 px-5 py-5 sm:grid-cols-[8rem_10rem_1fr] sm:items-start sm:gap-5 sm:px-6 ${
                    index > 0 ? "border-t border-line" : ""
                  }`}
                >
                  <h3 className="font-semibold tracking-[-0.02em] text-ink">{name}</h3>
                  <p className="font-mono text-[10px] uppercase tracking-[0.11em] text-accent">
                    {engine}
                  </p>
                  <p className="text-sm leading-6 text-zinc-600">{body}</p>
                </div>
              ))}
            </div>
          </section>

          <section id="models" className="scroll-mt-28">
            <SectionLabel>03 · Models &amp; privacy</SectionLabel>
            <h2 className="mt-3 max-w-3xl font-display text-4xl font-semibold leading-[0.98] tracking-[-0.05em] text-ink sm:text-5xl">
              Local is the default. Cloud is a choice.
            </h2>
            <div className="mt-8 grid gap-4 md:grid-cols-2">
              <article className="rounded-[1.5rem] border border-accent/15 bg-accent-soft p-6">
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-white text-accent shadow-sm">
                  <Box className="h-4 w-4" aria-hidden="true" />
                </span>
                <h3 className="mt-6 text-xl font-semibold tracking-[-0.03em] text-ink">
                  Stays on your Mac
                </h3>
                <p className="mt-2 text-sm leading-6 text-zinc-600">
                  Microphone audio, speech recognition, on-device polish, spoken answers, settings,
                  and searchable history.
                </p>
                <p className="mt-4 font-mono text-[10px] uppercase tracking-[0.12em] text-accent">
                  Phonon · TinyASR · Whisper · Qwen · Apple FM · Kokoro
                </p>
              </article>
              <article className={RESOURCE_CARD}>
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-paper text-zinc-600">
                  <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
                </span>
                <h3 className="mt-6 text-xl font-semibold tracking-[-0.03em] text-ink">
                  Leaves only when you ask
                </h3>
                <p className="mt-2 text-sm leading-6 text-zinc-600">
                  Update checks, model downloads you request, and text sent to a cloud AI provider
                  you explicitly configure and choose.
                </p>
                <p className="mt-4 font-mono text-[10px] uppercase tracking-[0.12em] text-zinc-500">
                  OpenAI · Anthropic · Gemini · xAI · more
                </p>
              </article>
            </div>
            <p className="mt-5">
              <TextLink href="https://github.com/GautamVhavle/Ground-Control#privacy">
                Read the complete privacy notes
              </TextLink>
            </p>
          </section>

          <section id="source" className="scroll-mt-28">
            <SectionLabel>04 · Build from source</SectionLabel>
            <h2 className="mt-3 max-w-3xl font-display text-4xl font-semibold leading-[0.98] tracking-[-0.05em] text-ink sm:text-5xl">
              A native app with an inspectable engine.
            </h2>
            <p className="mt-4 max-w-2xl leading-7 text-zinc-600">
              Building requires macOS 14 or later, Xcode Command Line Tools, Rust, Node.js 22+,
              pnpm 9+, Python 3.12, and uv.
            </p>
            <div className="mt-7">
              <CodeBlock>{`git clone https://github.com/GautamVhavle/Ground-Control.git
cd Ground-Control

pnpm install
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e "backend[all,dev,packaging]"

# Run the desktop app
bash scripts/macos/dev.sh`}</CodeBlock>
            </div>
            <p className="mt-4 text-sm leading-6 text-zinc-500">
              The Python engine owns transcription and model adapters. Tauri and Rust own the native
              desktop shell, permissions, hotkeys, and paste delivery. React renders the interface.
            </p>
          </section>

          <section>
            <SectionLabel>Reference shelf</SectionLabel>
            <h2 className="mt-3 font-display text-3xl font-semibold tracking-[-0.045em] text-ink sm:text-4xl">
              Go deeper in the repository.
            </h2>
            <div className="mt-7 grid gap-3 sm:grid-cols-2">
              {REFERENCE_DOCS.map((doc) => (
                <a
                  key={doc.file}
                  href={`${LINKS.repo}/blob/main/${doc.file}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="group rounded-[1.35rem] border border-line bg-white/75 p-5 transition-all hover:-translate-y-0.5 hover:border-accent/25 hover:bg-white hover:shadow-[0_18px_40px_-32px_rgba(21,94,239,0.45)]"
                >
                  <div className="flex items-start justify-between gap-4">
                    <h3 className="font-semibold tracking-[-0.025em] text-ink">{doc.title}</h3>
                    <ArrowUpRight
                      className="h-4 w-4 shrink-0 text-zinc-400 transition-all group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-accent"
                      aria-hidden="true"
                    />
                  </div>
                  <p className="mt-2 text-sm leading-6 text-zinc-600">{doc.description}</p>
                  <p className="mt-4 font-mono text-[9px] tracking-[0.08em] text-zinc-400">
                    {doc.file}
                  </p>
                </a>
              ))}
            </div>
          </section>
        </div>
      </div>
    </ResourceShell>
  );
}
