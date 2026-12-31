import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, ArrowUpRight, Download, Menu, X } from "lucide-react";
import { useState } from "react";
import type { ReactNode } from "react";

import { LINKS, assetUrl, currentRoute, sitePath } from "../../lib/constants";
import { Footer } from "../landing/Footer";
import { GithubMark } from "../ui/GithubMark";

const RESOURCE_LINKS = [
  { label: "Docs", path: "/docs" },
  { label: "Changelog", path: "/changelog" },
  { label: "Roadmap", path: "/roadmap" },
  { label: "Community", path: "/community" },
] as const;

const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-paper";

function ResourceHeader() {
  const [open, setOpen] = useState(false);
  const route = currentRoute();

  return (
    <header className="sticky top-0 z-50 border-b border-line/85 bg-paper/88 backdrop-blur-xl">
      <div className="mx-auto flex h-[68px] max-w-7xl items-center justify-between gap-5 px-5 sm:px-7">
        <a
          href={sitePath()}
          className={`flex shrink-0 items-center gap-2.5 rounded-lg ${FOCUS_RING}`}
          aria-label="Ground Control home"
        >
          <img
            src={assetUrl("logo.png")}
            alt=""
            className="h-7 w-7 rounded-[9px] object-contain shadow-[0_3px_9px_rgba(21,94,239,0.18)] ring-1 ring-black/5"
          />
          <span className="font-display text-[17px] font-semibold leading-none tracking-[-0.04em] text-ink">
            Ground Control
          </span>
        </a>

        <nav aria-label="Open source" className="hidden items-center gap-1 lg:flex">
          {RESOURCE_LINKS.map((link) => {
            const active = route === link.path;
            return (
              <a
                key={link.path}
                href={sitePath(link.path.slice(1))}
                aria-current={active ? "page" : undefined}
                className={`rounded-full px-3.5 py-2 text-[13px] font-medium transition-colors ${FOCUS_RING} ${
                  active ? "bg-white text-ink shadow-[0_4px_16px_-12px_rgba(16,20,27,0.55)]" : "text-zinc-600 hover:text-ink"
                }`}
              >
                {link.label}
              </a>
            );
          })}
        </nav>

        <div className="flex items-center gap-2">
          <a
            href={LINKS.repo}
            target="_blank"
            rel="noopener noreferrer"
            aria-label="Ground Control on GitHub"
            className={`hidden h-9 items-center gap-2 rounded-full px-3 text-[13px] font-medium text-zinc-700 hover:bg-white sm:inline-flex ${FOCUS_RING}`}
          >
            <GithubMark className="h-4 w-4" />
            <span className="hidden xl:inline">GitHub</span>
          </a>
          <a
            href={LINKS.releases}
            target="_blank"
            rel="noopener noreferrer"
            className={`inline-flex h-9 items-center gap-1.5 rounded-full bg-ink px-4 text-[13px] font-medium text-white transition-colors hover:bg-accent ${FOCUS_RING}`}
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            Download
          </a>
          <button
            type="button"
            onClick={() => setOpen((value) => !value)}
            aria-label={open ? "Close menu" : "Open menu"}
            aria-expanded={open}
            className={`flex h-10 w-10 items-center justify-center rounded-full text-zinc-600 hover:bg-white hover:text-ink lg:hidden ${FOCUS_RING}`}
          >
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      <AnimatePresence>
        {open && (
          <motion.nav
            aria-label="Open source"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            className="overflow-hidden border-t border-line bg-paper lg:hidden"
          >
            <div className="mx-auto grid max-w-7xl gap-1 px-5 py-4 sm:px-7">
              {RESOURCE_LINKS.map((link) => (
                <a
                  key={link.path}
                  href={sitePath(link.path.slice(1))}
                  aria-current={route === link.path ? "page" : undefined}
                  className={`flex min-h-11 items-center justify-between rounded-xl px-3 py-2.5 text-[15px] font-medium ${
                    route === link.path ? "bg-white text-ink" : "text-zinc-700"
                  }`}
                >
                  {link.label}
                  <ArrowUpRight className="h-4 w-4 text-zinc-400" />
                </a>
              ))}
              <a
                href={sitePath("privacy")}
                className="flex min-h-11 items-center justify-between rounded-xl px-3 py-2.5 text-[15px] font-medium text-zinc-700"
              >
                Privacy
                <ArrowUpRight className="h-4 w-4 text-zinc-400" />
              </a>
            </div>
          </motion.nav>
        )}
      </AnimatePresence>
    </header>
  );
}

export interface PageHeroProps {
  eyebrow: string;
  title: ReactNode;
  subtitle: string;
  children?: ReactNode;
}

/** Shared editorial opener for all open-source resource pages. */
export function PageHero({ eyebrow, title, subtitle, children }: PageHeroProps) {
  return (
    <section className="resource-paper relative overflow-hidden border-b border-line px-5 pb-16 pt-16 sm:px-7 sm:pb-20 sm:pt-20">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute right-[8%] top-8 h-56 w-56 rounded-full border border-accent/10 sm:h-80 sm:w-80"
      />
      <motion.div
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.65, ease: [0.16, 1, 0.3, 1] }}
        className="relative mx-auto max-w-7xl"
      >
        <p className="flex items-center gap-2.5 font-mono text-[10px] font-medium uppercase tracking-[0.2em] text-accent">
          <span className="signal-bars" aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
            <span />
          </span>
          {eyebrow}
        </p>
        <h1 className="mt-6 max-w-5xl font-display text-[clamp(3.2rem,7vw,6.4rem)] font-semibold leading-[0.88] tracking-[-0.065em] text-ink">
          {title}
        </h1>
        <p className="mt-7 max-w-2xl text-lg leading-8 text-zinc-600">{subtitle}</p>
        {children && <div className="mt-9">{children}</div>}
      </motion.div>
    </section>
  );
}

/** Shared page frame used by every resource route. */
export function ResourceShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen overflow-x-hidden bg-paper text-ink">
      <a
        href="#resource-main"
        className="fixed left-4 top-4 z-[100] -translate-y-24 rounded-full bg-ink px-4 py-2 text-sm font-medium text-white transition-transform focus:translate-y-0"
      >
        Skip to content
      </a>
      <ResourceHeader />
      <main id="resource-main">{children}</main>
      <Footer />
    </div>
  );
}

export function TextLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a
      href={href}
      target={href.startsWith("http") ? "_blank" : undefined}
      rel={href.startsWith("http") ? "noopener noreferrer" : undefined}
      className="group inline-flex items-center gap-1.5 font-semibold text-accent transition-colors hover:text-ink"
    >
      {children}
      <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" aria-hidden="true" />
    </a>
  );
}

export const RESOURCE_CARD =
  "rounded-[1.5rem] border border-line bg-white/86 p-6 shadow-[0_18px_48px_-38px_rgba(16,20,27,0.45)]";

export const RESOURCE_FOCUS_RING = FOCUS_RING;
