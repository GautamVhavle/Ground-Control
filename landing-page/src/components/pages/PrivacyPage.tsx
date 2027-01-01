import {
  ArrowDown,
  Check,
  CloudOff,
  Database,
  FileKey2,
  History,
  Laptop,
  Mic2,
  RefreshCw,
  ShieldCheck,
  Volume2,
  WifiOff,
} from "lucide-react";

import { LINKS } from "../../lib/constants";
import { PageHero, RESOURCE_CARD, ResourceShell, TextLink } from "./ResourceShell";

const LOCAL_STEPS = [
  { icon: Mic2, title: "Microphone", detail: "Audio is captured by the native app." },
  { icon: Laptop, title: "Speech to text", detail: "Phonon 2.5, TinyASR or an optional Whisper model runs locally." },
  { icon: FileKey2, title: "Polish", detail: "Default, tone, translation, and local prompts use the selected on-device engine." },
  { icon: History, title: "History", detail: "Transcripts, settings, modes, and imports remain in local app data." },
] as const;

const STORAGE = [
  ["Settings, transcripts, custom modes, and imports", "~/Library/Application Support/Ground Control"],
  ["Downloaded speech, polish, voice, and imported models", "~/Library/Caches/Ground Control/models"],
] as const;

const NETWORK_EVENTS = [
  {
    icon: RefreshCw,
    title: "Signed update checks",
    body: "Checks the public GitHub Release feed. An update is verified before installation and keeps a pre-update backup.",
  },
  {
    icon: Database,
    title: "Model downloads you choose",
    body: "Fetches the selected model from its pinned source, then verifies the archive's SHA-256 digest.",
  },
  {
    icon: CloudOff,
    title: "Cloud providers you configure",
    body: "Sends only the text needed for the feature you explicitly choose. Speech audio still stays local.",
  },
] as const;

/** Plain-language explanation of the product's privacy boundary. */
export function PrivacyPage() {
  return (
    <ResourceShell>
      <PageHero
        eyebrow="Privacy · The actual boundary"
        title={
          <>
            Private by default.{" "}
            <span className="editorial-italic font-normal text-accent">Local by design.</span>
          </>
        }
        subtitle="Privacy should be something you can trace, not a badge at the bottom of the page. This is what stays on your Mac, what can use the network, and where your data lives."
      >
        <TextLink href={`${LINKS.repo}#privacy`}>Read the privacy notes in the repository</TextLink>
      </PageHero>

      <div className="mx-auto max-w-7xl px-5 py-16 sm:px-7 sm:py-20">
        <section className="grid gap-4 md:grid-cols-2">
          <article className="relative overflow-hidden rounded-[2rem] border border-accent/15 bg-[#eaf2ff] p-7 sm:p-9">
            <div
              aria-hidden="true"
              className="absolute -right-24 -top-24 h-64 w-64 rounded-full border border-accent/10"
            />
            <span className="flex h-11 w-11 items-center justify-center rounded-[0.9rem] bg-accent text-white shadow-[0_12px_26px_-16px_rgba(21,94,239,0.9)]">
              <Laptop className="h-5 w-5" aria-hidden="true" />
            </span>
            <p className="mt-8 font-mono text-[9px] uppercase tracking-[0.15em] text-accent">
              Your Mac
            </p>
            <h2 className="mt-2 font-display text-4xl font-semibold leading-[0.95] tracking-[-0.05em] text-ink">
              The default path never needs a cloud account.
            </h2>
            <p className="mt-4 max-w-lg text-base leading-7 text-zinc-600">
              Audio, transcription, on-device polish, spoken answers, settings, and searchable
              history are handled locally. Core dictation continues without a network connection.
            </p>
            <div className="mt-7 flex flex-wrap gap-2">
              {["No account", "No telemetry", "Local audio", "Local history"].map((item) => (
                <span
                  key={item}
                  className="inline-flex items-center gap-1.5 rounded-full border border-accent/15 bg-white/70 px-3 py-1.5 text-xs font-medium text-zinc-700"
                >
                  <Check className="h-3 w-3 text-accent" aria-hidden="true" />
                  {item}
                </span>
              ))}
            </div>
          </article>

          <article className="rounded-[2rem] border border-line bg-white/82 p-7 shadow-[0_24px_65px_-48px_rgba(16,20,27,0.5)] sm:p-9">
            <span className="flex h-11 w-11 items-center justify-center rounded-[0.9rem] bg-paper text-ink">
              <WifiOff className="h-5 w-5" aria-hidden="true" />
            </span>
            <p className="mt-8 font-mono text-[9px] uppercase tracking-[0.15em] text-zinc-500">
              Network access
            </p>
            <h2 className="mt-2 font-display text-4xl font-semibold leading-[0.95] tracking-[-0.05em] text-ink">
              Three reasons the app opens a connection.
            </h2>
            <ul className="mt-7 space-y-5">
              {NETWORK_EVENTS.map((item) => (
                <li key={item.title} className="grid grid-cols-[2.25rem_1fr] gap-3">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full bg-paper text-accent">
                    <item.icon className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <div>
                    <h3 className="font-semibold tracking-[-0.02em] text-ink">{item.title}</h3>
                    <p className="mt-1 text-sm leading-6 text-zinc-600">{item.body}</p>
                  </div>
                </li>
              ))}
            </ul>
          </article>
        </section>

        <section className="mt-24">
          <p className="font-mono text-[10px] font-medium uppercase tracking-[0.18em] text-accent">
            Follow one sentence
          </p>
          <h2 className="mt-3 max-w-3xl font-display text-4xl font-semibold leading-[0.98] tracking-[-0.05em] text-ink sm:text-5xl">
            From a breath to the cursor.
          </h2>
          <div className="mt-9 grid gap-3 md:grid-cols-4">
            {LOCAL_STEPS.map((step, index) => (
              <div key={step.title} className="relative">
                <article className={RESOURCE_CARD}>
                  <div className="flex items-center justify-between">
                    <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-accent-soft text-accent">
                      <step.icon className="h-4 w-4" aria-hidden="true" />
                    </span>
                    <span className="rounded-full bg-emerald/10 px-2.5 py-1 font-mono text-[8px] uppercase tracking-[0.12em] text-emerald">
                      On device
                    </span>
                  </div>
                  <h3 className="mt-8 font-semibold tracking-[-0.025em] text-ink">{step.title}</h3>
                  <p className="mt-2 text-sm leading-6 text-zinc-600">{step.detail}</p>
                </article>
                {index < LOCAL_STEPS.length - 1 && (
                  <ArrowDown
                    className="mx-auto my-1 h-4 w-4 text-accent/45 md:hidden"
                    aria-hidden="true"
                  />
                )}
              </div>
            ))}
          </div>
          <div className="mt-4 flex items-center gap-3 rounded-[1.25rem] border border-line bg-white/60 px-4 py-3 text-sm text-zinc-600">
            <Volume2 className="h-4 w-4 shrink-0 text-accent" aria-hidden="true" />
            Voice Agent adds an optional Kokoro speech worker on your Mac. The answer text crosses
            the network only if you chose a cloud AI provider to generate it.
          </div>
        </section>

        <section className="mt-24 grid gap-10 lg:grid-cols-[0.78fr_1.22fr]">
          <div>
            <p className="font-mono text-[10px] font-medium uppercase tracking-[0.18em] text-accent">
              Data on disk
            </p>
            <h2 className="mt-3 font-display text-4xl font-semibold leading-[0.98] tracking-[-0.05em] text-ink sm:text-5xl">
              You can see where everything lives.
            </h2>
            <p className="mt-4 text-base leading-7 text-zinc-600">
              Settings and models stay in ordinary macOS application directories. Removing a
              by-reference model import unregisters it without deleting your original file.
            </p>
          </div>
          <div className="overflow-hidden rounded-[1.5rem] border border-line bg-white/82">
            {STORAGE.map(([label, path], index) => (
              <div key={label} className={`p-5 sm:p-6 ${index > 0 ? "border-t border-line" : ""}`}>
                <p className="text-sm font-semibold text-ink">{label}</p>
                <code className="mt-2 block overflow-x-auto whitespace-nowrap rounded-lg bg-paper px-3 py-2 font-mono text-[11px] text-zinc-600">
                  {path}
                </code>
              </div>
            ))}
            <div className="grid gap-3 border-t border-line p-5 sm:grid-cols-2 sm:p-6">
              <div className="rounded-xl bg-accent-soft p-4">
                <ShieldCheck className="h-4 w-4 text-accent" aria-hidden="true" />
                <p className="mt-2 text-sm font-semibold text-ink">Cloud keys stay local</p>
                <p className="mt-1 text-xs leading-5 text-zinc-600">
                  Provider keys are stored on your Mac and masked in the interface.
                </p>
              </div>
              <div className="rounded-xl bg-paper p-4">
                <CloudOff className="h-4 w-4 text-accent" aria-hidden="true" />
                <p className="mt-2 text-sm font-semibold text-ink">No analytics SDK</p>
                <p className="mt-1 text-xs leading-5 text-zinc-600">
                  Ground Control does not include a product analytics or telemetry SDK.
                </p>
              </div>
            </div>
          </div>
        </section>

        <section className="mt-24 rounded-[2rem] border border-accent/15 bg-[#eaf2ff] px-6 py-10 sm:px-10 sm:py-12">
          <div className="grid gap-8 lg:grid-cols-[1fr_auto] lg:items-end">
            <div>
              <p className="font-mono text-[10px] font-medium uppercase tracking-[0.18em] text-accent">
                Audit the claim
              </p>
              <h2 className="mt-3 max-w-3xl font-display text-4xl font-semibold leading-[0.96] tracking-[-0.05em] text-ink sm:text-5xl">
                The source is the receipt.
              </h2>
              <p className="mt-4 max-w-2xl text-base leading-7 text-zinc-600">
                The desktop shell, local engine, provider routes, updater, and privacy behavior are
                public under the MIT license. Read the implementation or bring a question to the
                issue tracker.
              </p>
            </div>
            <div className="flex flex-wrap gap-3">
              <TextLink href={LINKS.architecture}>Architecture guide</TextLink>
              <TextLink href={LINKS.repo}>Source code</TextLink>
            </div>
          </div>
        </section>
      </div>
    </ResourceShell>
  );
}
