import { AnimatePresence, motion, useMotionValueEvent, useScroll } from "framer-motion";
import { ArrowUpRight, Download, Menu, X } from "lucide-react";
import { useEffect, useState } from "react";

import { APP_VERSION, LINKS, assetUrl, sitePath } from "../../lib/constants";
import { GithubMark } from "../ui/GithubMark";

interface NavLink {
  label: string;
  id: string;
  isNew?: boolean;
}

const NAV_LINKS: readonly NavLink[] = [
  { label: "Dictate", id: "dictate" },
  { label: "Modes", id: "modes" },
  { label: "Voice", id: "voice", isNew: true },
  { label: "Privacy", id: "privacy" },
  { label: "FAQ", id: "faq" },
];

const HEADER_OFFSET_PX = 80;
const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-paper";

function scrollToSection(id: string) {
  const el = document.getElementById(id);
  if (!el) return;
  const top = el.getBoundingClientRect().top + window.scrollY - HEADER_OFFSET_PX;
  window.scrollTo({ top, behavior: "smooth" });
}

function NewBadge() {
  return (
    <span className="ml-1.5 rounded-full bg-accent-soft px-1.5 py-px text-[8px] font-semibold uppercase tracking-[0.08em] text-accent">
      New
    </span>
  );
}

/** Sticky daylight-glass header for the product narrative. */
export function Header() {
  const { scrollY } = useScroll();
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useMotionValueEvent(scrollY, "change", (latest) => setScrolled(latest > 20));

  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileOpen]);

  const headerSurface =
    scrolled || mobileOpen
      ? "border-b border-line/85 bg-paper/82 shadow-[0_10px_40px_-32px_rgba(16,20,27,0.42)] backdrop-blur-xl"
      : "border-b border-transparent bg-transparent";

  return (
    <header className={`fixed inset-x-0 top-0 z-50 transition-colors duration-300 ${headerSurface}`}>
      <div className="mx-auto max-w-7xl px-5 sm:px-7">
        <div className="flex h-[68px] items-center justify-between gap-5">
          <a
            href={sitePath()}
            className={`group flex shrink-0 items-center gap-2.5 rounded-lg ${FOCUS_RING}`}
            aria-label="Ground Control home"
          >
            <img
              src={assetUrl("logo.png")}
              alt=""
              className="h-7 w-7 rounded-[9px] object-contain shadow-[0_3px_9px_rgba(21,94,239,0.18)] ring-1 ring-black/5 transition-transform duration-300 group-hover:-translate-y-0.5"
            />
            <span className="font-display text-[17px] font-semibold leading-none tracking-[-0.04em] text-ink">
              Ground Control
            </span>
            <span className="ml-0.5 hidden rounded-full border border-line bg-white/75 px-2 py-0.5 font-mono text-[9px] leading-none text-zinc-500 xl:inline-block">
              v{APP_VERSION}
            </span>
          </a>

          <nav aria-label="Sections" className="hidden items-center gap-0.5 lg:flex">
            {NAV_LINKS.map((link) => (
              <button
                key={link.id}
                type="button"
                onClick={() => scrollToSection(link.id)}
                className={`relative flex items-center rounded-full px-3 py-2 text-[13px] font-medium text-zinc-600 transition-colors hover:bg-white/70 hover:text-ink ${FOCUS_RING}`}
              >
                {link.label}
                {link.isNew && <NewBadge />}
              </button>
            ))}
            <a
              href={sitePath("docs")}
              className={`flex items-center gap-1 rounded-full px-3 py-2 text-[13px] font-medium text-zinc-600 transition-colors hover:bg-white/70 hover:text-ink ${FOCUS_RING}`}
            >
              Docs
              <ArrowUpRight className="h-3 w-3 text-zinc-400" aria-hidden="true" />
            </a>
          </nav>

          <div className="flex shrink-0 items-center gap-2">
            <a
              href={LINKS.repo}
              target="_blank"
              rel="noopener noreferrer"
              aria-label="Source code on GitHub"
              className={`hidden h-9 items-center gap-2 rounded-full px-3.5 text-[13px] font-medium text-zinc-700 transition-colors hover:bg-white hover:text-ink sm:inline-flex ${FOCUS_RING}`}
            >
              <GithubMark className="h-4 w-4" />
              <span>GitHub</span>
            </a>
            <a
              href={LINKS.releases}
              target="_blank"
              rel="noopener noreferrer"
              className={`inline-flex h-9 items-center gap-1.5 rounded-full bg-ink px-4 text-[13px] font-medium text-white shadow-[0_8px_22px_-10px_rgba(16,20,27,0.75)] transition-transform hover:-translate-y-0.5 active:translate-y-0 ${FOCUS_RING}`}
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="sm:hidden">Download</span>
              <span className="hidden sm:inline">Download for Mac</span>
            </a>
            <button
              type="button"
              onClick={() => setMobileOpen((open) => !open)}
              className={`flex h-10 w-10 items-center justify-center rounded-full text-zinc-600 transition-colors hover:bg-white hover:text-ink lg:hidden ${FOCUS_RING}`}
              aria-label={mobileOpen ? "Close menu" : "Open menu"}
              aria-expanded={mobileOpen}
              aria-controls="mobile-nav"
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </div>
      </div>

      <AnimatePresence>
        {mobileOpen && (
          <motion.nav
            id="mobile-nav"
            aria-label="Sections"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
            className="overflow-hidden border-t border-line bg-paper/96 backdrop-blur-xl lg:hidden"
          >
            <div className="mx-auto grid max-w-7xl gap-0.5 px-5 py-4 sm:px-7">
              {NAV_LINKS.map((link) => (
                <button
                  key={link.id}
                  type="button"
                  onClick={() => {
                    scrollToSection(link.id);
                    setMobileOpen(false);
                  }}
                  className="flex min-h-11 items-center rounded-xl px-3 py-2.5 text-left text-[15px] font-medium text-zinc-700 hover:bg-white hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                >
                  {link.label}
                  {link.isNew && <NewBadge />}
                </button>
              ))}
              <div className="my-2 h-px bg-line" />
              <a
                href={sitePath("docs")}
                className="flex min-h-11 items-center justify-between rounded-xl px-3 py-2.5 text-[15px] font-medium text-zinc-700 hover:bg-white hover:text-ink"
              >
                Docs &amp; guides
                <ArrowUpRight className="h-4 w-4" />
              </a>
              <a
                href={LINKS.repo}
                target="_blank"
                rel="noopener noreferrer"
                className="flex min-h-11 items-center gap-2 rounded-xl px-3 py-2.5 text-[15px] font-medium text-zinc-700 hover:bg-white hover:text-ink"
              >
                <GithubMark className="h-4 w-4" />
                GitHub
              </a>
            </div>
          </motion.nav>
        )}
      </AnimatePresence>
    </header>
  );
}
