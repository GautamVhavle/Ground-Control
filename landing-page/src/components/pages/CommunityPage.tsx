import {
  ArrowUpRight,
  BookOpen,
  Bug,
  Check,
  Code2,
  GitPullRequest,
  HeartHandshake,
  MessageSquareText,
  Plug,
  ShieldCheck,
} from "lucide-react";

import { LINKS } from "../../lib/constants";
import { PageHero, RESOURCE_CARD, ResourceShell, TextLink } from "./ResourceShell";

const CONTRIBUTIONS = [
  {
    icon: Bug,
    title: "Report a sharp bug",
    body: "Include steps to reproduce, what you expected, what happened, and your macOS and app version.",
  },
  {
    icon: Code2,
    title: "Send a focused fix",
    body: "Keep the change narrow, explain the why, and bring tests or measurements that support it.",
  },
  {
    icon: Plug,
    title: "Add an engine or provider",
    body: "Speech engines, local runtimes, and LLM providers are welcome when they respect the module boundaries.",
  },
  {
    icon: BookOpen,
    title: "Make the docs truer",
    body: "Clear setup steps, corrected examples, and honest limitations are useful contributions on their own.",
  },
] as const;

const FLOW = [
  ["01", "Find or frame the problem", "Open an issue for bugs and larger ideas so the behavior can be agreed before the diff grows."],
  ["02", "Work small", "Fork the repository, branch from main, and keep one coherent change in each pull request."],
  ["03", "Verify the edges", "Run the closest checks, add tests for new behavior, and include screenshots for interface changes."],
  ["04", "Explain the tradeoff", "Describe what changed, why it belongs, how it was tested, and anything it does not solve."],
] as const;

const PR_CHECKS = [
  "Backend unit tests and focused runtime checks pass",
  "Desktop tests, TypeScript, and ESLint are clean",
  "New API routes or storage changes have matching documentation",
  "New behavior includes tests and an offline-friendly path",
  "No telemetry, hidden upload, or privacy regression is introduced",
] as const;

/** Contribution guide and community entry points. */
export function CommunityPage() {
  return (
    <ResourceShell>
      <PageHero
        eyebrow="Community · Build it with us"
        title={
          <>
            Useful software is a{" "}
            <span className="editorial-italic font-normal text-accent">group project.</span>
          </>
        }
        subtitle="Ground Control is small enough to understand and broad enough to need many kinds of craft. You can improve the native shell, the local engine, a provider adapter, a test, or a sentence in the docs."
      >
        <div className="flex flex-wrap gap-3">
          <a
            href={LINKS.issues}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex h-11 items-center gap-2 rounded-full bg-ink px-5 text-sm font-semibold text-white transition-colors hover:bg-accent"
          >
            Browse open issues <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
          </a>
          <a
            href={LINKS.contributing}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex h-11 items-center gap-2 rounded-full border border-line bg-white/70 px-5 text-sm font-semibold text-ink hover:bg-white"
          >
            Read the contributing guide
          </a>
        </div>
      </PageHero>

      <div className="mx-auto max-w-7xl px-5 py-16 sm:px-7 sm:py-20">
        <section>
          <p className="font-mono text-[10px] font-medium uppercase tracking-[0.18em] text-accent">
            Where you can help
          </p>
          <h2 className="mt-3 max-w-3xl font-display text-4xl font-semibold leading-[0.98] tracking-[-0.05em] text-ink sm:text-5xl">
            There is more than one way to move the project forward.
          </h2>
          <div className="mt-9 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            {CONTRIBUTIONS.map((item, index) => (
              <article
                key={item.title}
                className="relative overflow-hidden rounded-[1.6rem] border border-line bg-white/84 p-6 shadow-[0_20px_50px_-42px_rgba(16,20,27,0.45)]"
              >
                <div className="flex items-center justify-between">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-soft text-accent">
                    <item.icon className="h-4.5 w-4.5" aria-hidden="true" />
                  </span>
                  <span className="font-mono text-[9px] tracking-[0.14em] text-zinc-300">
                    0{index + 1}
                  </span>
                </div>
                <h3 className="mt-8 text-lg font-semibold tracking-[-0.025em] text-ink">
                  {item.title}
                </h3>
                <p className="mt-2 text-sm leading-6 text-zinc-600">{item.body}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="mt-24 grid gap-8 lg:grid-cols-[1fr_0.9fr]">
          <div className="rounded-[2rem] border border-line bg-white/76 p-6 sm:p-9">
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-ink text-white">
                <GitPullRequest className="h-4.5 w-4.5" aria-hidden="true" />
              </span>
              <div>
                <p className="font-mono text-[9px] uppercase tracking-[0.14em] text-accent">
                  Pull request path
                </p>
                <h2 className="font-display text-2xl font-semibold tracking-[-0.04em] text-ink">
                  From curiosity to merged change
                </h2>
              </div>
            </div>
            <ol className="mt-8 space-y-1">
              {FLOW.map(([number, title, body], index) => (
                <li key={number} className="grid grid-cols-[2.4rem_1fr] gap-4 py-5">
                  <span className="flex h-8 w-8 items-center justify-center rounded-full border border-accent/20 bg-accent-soft font-mono text-[9px] font-semibold text-accent">
                    {number}
                  </span>
                  <div className={index < FLOW.length - 1 ? "border-b border-line pb-5" : ""}>
                    <h3 className="font-semibold tracking-[-0.02em] text-ink">{title}</h3>
                    <p className="mt-1.5 text-sm leading-6 text-zinc-600">{body}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>

          <aside className="overflow-hidden rounded-[2rem] border border-accent/15 bg-[#eaf2ff] p-6 sm:p-9">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-white text-accent shadow-sm">
              <HeartHandshake className="h-4.5 w-4.5" aria-hidden="true" />
            </span>
            <p className="mt-7 font-mono text-[9px] uppercase tracking-[0.14em] text-accent">
              Before you open the PR
            </p>
            <h2 className="mt-2 font-display text-3xl font-semibold leading-tight tracking-[-0.045em] text-ink">
              A small, verified change is a generous one.
            </h2>
            <ul className="mt-6 space-y-3">
              {PR_CHECKS.map((check) => (
                <li key={check} className="flex gap-3 text-sm leading-6 text-zinc-700">
                  <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-accent text-white">
                    <Check className="h-3 w-3" aria-hidden="true" />
                  </span>
                  {check}
                </li>
              ))}
            </ul>
            <div className="mt-7 border-t border-accent/10 pt-5">
              <TextLink href={LINKS.contributing}>Contributing checklist</TextLink>
            </div>
          </aside>
        </section>

        <section className="mt-20 grid gap-4 md:grid-cols-3">
          <article className={RESOURCE_CARD}>
            <MessageSquareText className="h-5 w-5 text-accent" aria-hidden="true" />
            <h2 className="mt-5 text-lg font-semibold tracking-[-0.025em] text-ink">
              Ask with context
            </h2>
            <p className="mt-2 text-sm leading-6 text-zinc-600">
              Search first, then include the environment, logs, and behavior that make the question
              answerable.
            </p>
            <div className="mt-5">
              <TextLink href={LINKS.issues}>Issues</TextLink>
            </div>
          </article>
          <article className={RESOURCE_CARD}>
            <HeartHandshake className="h-5 w-5 text-accent" aria-hidden="true" />
            <h2 className="mt-5 text-lg font-semibold tracking-[-0.025em] text-ink">
              Keep the room kind
            </h2>
            <p className="mt-2 text-sm leading-6 text-zinc-600">
              Participation follows the Contributor Covenant. Review difficult ideas directly and
              treat people with care.
            </p>
            <div className="mt-5">
              <TextLink href={LINKS.conduct}>Code of Conduct</TextLink>
            </div>
          </article>
          <article className={RESOURCE_CARD}>
            <ShieldCheck className="h-5 w-5 text-accent" aria-hidden="true" />
            <h2 className="mt-5 text-lg font-semibold tracking-[-0.025em] text-ink">
              Report security privately
            </h2>
            <p className="mt-2 text-sm leading-6 text-zinc-600">
              Do not publish exploit details in an issue. Use the repository security policy to make
              a responsible report.
            </p>
            <div className="mt-5">
              <TextLink href={LINKS.security}>Security policy</TextLink>
            </div>
          </article>
        </section>
      </div>
    </ResourceShell>
  );
}
