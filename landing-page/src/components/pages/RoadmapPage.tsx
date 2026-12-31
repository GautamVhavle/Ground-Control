import { Check, CircleDashed, Compass, LockKeyhole, Plug, Users } from "lucide-react";

import { LINKS } from "../../lib/constants";
import { PageHero, ResourceShell, TextLink } from "./ResourceShell";

const SHIPPED = [
  {
    title: "Fast local dictation",
    body: "Phonon 2.5 English on Apple silicon, a global Option hold, native paste, and clipboard restore.",
  },
  {
    title: "Model-backed polish",
    body: "Local Qwen and eligible Apple Foundation Models, custom transformations, and a Cloud Polish option.",
  },
  {
    title: "Bring your own engines",
    body: "On-demand models, by-reference imports, remote providers, and OpenCode Go subscriptions.",
  },
  {
    title: "A spoken conversation",
    body: "Voice Agent with screenshots and files, interruptible Kokoro speech, follow-ups, and a persistent workspace.",
  },
  {
    title: "Updates that protect your data",
    body: "Signed background updates, a pre-update snapshot, and three recent local backups.",
  },
  {
    title: "A native Mac surface",
    body: "A borderless voice meter, menu-bar behavior, permission recovery, and a compact glass interface.",
  },
] as const;

const PLANNED = [
  {
    icon: LockKeyhole,
    title: "Developer ID signing & notarization",
    body: "Make the public macOS download recognizable to Gatekeeper without asking people to talk past a warning.",
    detail: "macOS distribution",
  },
  {
    icon: Plug,
    title: "Community plugin API",
    body: "Let contributors add speech engines, providers, and focused extensions without changing the core pipeline.",
    detail: "Extensibility",
  },
  {
    icon: Compass,
    title: "Windows release",
    body: "Bring the voice layer to Windows after the macOS experience is mature and its foundations are stable.",
    detail: "Platform · after macOS",
  },
] as const;

const PRINCIPLES = [
  {
    icon: Users,
    title: "Finish the everyday path first",
    body: "A faster hold-to-paste loop matters more than adding another surface that needs attention.",
  },
  {
    icon: LockKeyhole,
    title: "Privacy is part of the architecture",
    body: "Features should keep audio and history local unless a person deliberately chooses a remote provider.",
  },
  {
    icon: Check,
    title: "Evidence travels with the change",
    body: "Tests, measurements, and clear limitations make progress auditable instead of promotional.",
  },
] as const;

/** Honest public roadmap with shipped and planned work separated. */
export function RoadmapPage() {
  return (
    <ResourceShell>
      <PageHero
        eyebrow="Roadmap · Public by default"
        title={
          <>
            The next stop is already on the{" "}
            <span className="editorial-italic font-normal text-accent">board.</span>
          </>
        }
        subtitle="Ground Control ships one focused improvement at a time. Here is what is already working, what is planned next, and what guides the order."
      >
        <div className="flex flex-wrap items-center gap-3 text-sm text-zinc-600">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald/20 bg-emerald/5 px-3 py-1.5 font-mono text-[9px] uppercase tracking-[0.12em] text-emerald">
            <Check className="h-3 w-3" aria-hidden="true" /> Shipped
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-accent/20 bg-accent-soft px-3 py-1.5 font-mono text-[9px] uppercase tracking-[0.12em] text-accent">
            <CircleDashed className="h-3 w-3" aria-hidden="true" /> Planned
          </span>
          <span>No invented dates. Progress lands in the public changelog.</span>
        </div>
      </PageHero>

      <div className="mx-auto max-w-7xl px-5 py-16 sm:px-7 sm:py-20">
        <section>
          <div className="flex flex-wrap items-end justify-between gap-5">
            <div>
              <p className="font-mono text-[10px] font-medium uppercase tracking-[0.18em] text-accent">
                On the roadmap
              </p>
              <h2 className="mt-3 font-display text-4xl font-semibold leading-none tracking-[-0.05em] text-ink sm:text-5xl">
                What comes next.
              </h2>
            </div>
            <p className="max-w-md text-sm leading-6 text-zinc-500">
              These are real areas of work, not release promises. Each one needs design, testing, and
              a path that fits the local-first architecture.
            </p>
          </div>

          <div className="mt-9 grid gap-4 md:grid-cols-3">
            {PLANNED.map((item, index) => (
              <article
                key={item.title}
                className="group relative overflow-hidden rounded-[1.75rem] border border-line bg-white/86 p-6 shadow-[0_22px_55px_-42px_rgba(16,20,27,0.5)] transition-all hover:-translate-y-1 hover:border-accent/25 hover:shadow-[0_26px_60px_-38px_rgba(21,94,239,0.42)] sm:p-7"
              >
                <div
                  aria-hidden="true"
                  className="absolute -right-16 -top-16 h-40 w-40 rounded-full bg-accent-soft transition-transform duration-500 group-hover:scale-125"
                />
                <div className="relative flex items-center justify-between">
                  <span className="flex h-11 w-11 items-center justify-center rounded-[0.9rem] bg-accent text-white shadow-[0_10px_24px_-14px_rgba(21,94,239,0.8)]">
                    <item.icon className="h-5 w-5" aria-hidden="true" />
                  </span>
                  <span className="font-mono text-[9px] uppercase tracking-[0.13em] text-accent">
                    0{index + 1} · Planned
                  </span>
                </div>
                <p className="relative mt-8 font-mono text-[9px] uppercase tracking-[0.14em] text-zinc-400">
                  {item.detail}
                </p>
                <h3 className="relative mt-2 text-xl font-semibold tracking-[-0.035em] text-ink">
                  {item.title}
                </h3>
                <p className="relative mt-3 text-sm leading-6 text-zinc-600">{item.body}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="mt-24 grid gap-12 lg:grid-cols-[0.72fr_1.28fr]">
          <div className="lg:sticky lg:top-28 lg:self-start">
            <p className="font-mono text-[10px] font-medium uppercase tracking-[0.18em] text-emerald">
              Shipped foundation
            </p>
            <h2 className="mt-3 font-display text-4xl font-semibold leading-none tracking-[-0.05em] text-ink sm:text-5xl">
              Already in your hands.
            </h2>
            <p className="mt-4 max-w-md text-base leading-7 text-zinc-600">
              Checked items from the repository roadmap are not future claims. They are capabilities
              already present in the public codebase and release record.
            </p>
            <div className="mt-6">
              <TextLink href={`${LINKS.repo}#roadmap`}>See the living checklist</TextLink>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            {SHIPPED.map((item) => (
              <article
                key={item.title}
                className="rounded-[1.4rem] border border-line bg-white/78 p-5"
              >
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-emerald/10 text-emerald">
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                </span>
                <h3 className="mt-4 font-semibold tracking-[-0.025em] text-ink">{item.title}</h3>
                <p className="mt-2 text-sm leading-6 text-zinc-600">{item.body}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="mt-24 overflow-hidden rounded-[2rem] border border-accent/15 bg-[#eaf2ff] px-6 py-10 sm:px-10 sm:py-12">
          <p className="font-mono text-[10px] font-medium uppercase tracking-[0.18em] text-accent">
            How work is chosen
          </p>
          <h2 className="mt-3 max-w-3xl font-display text-4xl font-semibold leading-[0.95] tracking-[-0.05em] text-ink sm:text-5xl">
            A short roadmap needs a clear compass.
          </h2>
          <div className="mt-9 grid gap-4 md:grid-cols-3">
            {PRINCIPLES.map((principle) => (
              <article key={principle.title} className="rounded-[1.35rem] border border-white/90 bg-white/64 p-5">
                <principle.icon className="h-5 w-5 text-accent" aria-hidden="true" />
                <h3 className="mt-5 font-semibold tracking-[-0.025em] text-ink">
                  {principle.title}
                </h3>
                <p className="mt-2 text-sm leading-6 text-zinc-600">{principle.body}</p>
              </article>
            ))}
          </div>
        </section>
      </div>
    </ResourceShell>
  );
}
