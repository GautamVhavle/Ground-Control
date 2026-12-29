import { AnimatePresence, motion, useMotionValueEvent, useScroll } from "framer-motion";
import { Download, Menu, X } from "lucide-react";
import { useEffect, useState } from "react";

import { APP_VERSION, LINKS, assetUrl } from "../../lib/constants";
import { GithubMark } from "../ui/GithubMark";

interface NavLink {
  label: string;
  id: string;
  isNew?: boolean;
}

const NAV_LINKS: readonly NavLink[] = [
  { label: "How it works", id: "how-it-works" },
  { label: "Modes", id: "modes" },
  { label: "Use cases", id: "use-cases" },
  { label: "Voice", id: "voice", isNew: true },
  { label: "Privacy", id: "privacy" },
  { label: "FAQ", id: "faq" },
];

const HEADER_OFFSET_PX = 72;
const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-paper";

function scrollToSection(id: string) {
  const el = document.getElementById(id);
  if (!el) return;
  const top = el.getBoundingClientRect().top + window.scrollY - HEADER_OFFSET_PX;
  window.scrollTo({ top, behavior: "smooth" });
}

/** Small "NEW" pill shown next to fresh nav entries. */
function NewBadge() {
  return (
    <span className="ml-1.5 rounded-full bg-accent-soft px-1.5 py-px text-[9px] font-semibold uppercase tracking-[0.06em] text-accent">
      New
    </span>
  );
}

/** Sticky site header with section navigation and a download button. */
export function Header() {
  const { scrollY } = useScroll();
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useMotionValueEvent(scrollY, "change", (latest) => {
    setScrolled(latest > 24);
  });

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
      ? "border-b border-line bg-paper/80 backdrop-blur-xl"
      : "border-b border-transparent bg-transparent";

  return (
    <header className={`fixed inset-x-0 top-0 z-50 transition-colors duration-300 ${headerSurface}`}>
      <div className="mx-auto max-w-6xl px-5 sm:px-6">
        <div className="flex h-16 items-center justify-between">
          <a
            href="/"
            className={`group flex shrink-0 items-center gap-2.5 rounded-lg ${FOCUS_RING}`}
            aria-label="Ground Control home"
          >
            <img
              src={assetUrl("logo.png")}
              alt=""
              className="h-7 w-7 rounded-[9px] object-contain shadow-[0_2px_6px_rgba(17,17,19,0.18)] ring-1 ring-black/5 transition-transform duration-300 group-hover:scale-105"
            />
            <span className="font-display text-[17px] font-semibold leading-none tracking-[-0.035em] text-ink">
              Ground Control
            </span>
            <span className="ml-0.5 hidden rounded-full border border-line bg-white/70 px-2 py-0.5 font-mono text-[10px] leading-none text-zinc-500 md:inline-block">
              v{APP_VERSION}
            </span>
          </a>

          <nav aria-label="Sections" className="hidden items-center gap-0.5 lg:flex">
            {NAV_LINKS.map((link) => (
              <button
                key={link.id}
                type="button"
                onClick={() => scrollToSection(link.id)}
                className={`relative flex items-center rounded-lg px-3 py-2 text-[13px] font-medium text-zinc-600 transition-colors after:absolute after:inset-x-3 after:bottom-1 after:h-px after:origin-left after:scale-x-0 after:bg-ink after:transition-transform after:duration-200 hover:text-ink hover:after:scale-x-100 ${FOCUS_RING}`}
              >
                {link.label}
                {link.isNew && <NewBadge />}
              </button>
            ))}
          </nav>

          <div className="flex shrink-0 items-center gap-2">
            <a
              href={LINKS.repo}
              target="_blank"
              rel="noopener noreferrer"
              aria-label="Source code on GitHub"
              className={`hidden h-9 items-center gap-2 rounded-full border border-line bg-white px-3.5 text-[13px] font-medium text-zinc-700 shadow-[0_1px_2px_rgba(17,17,19,0.04)] transition-colors hover:border-line-strong hover:text-ink sm:inline-flex ${FOCUS_RING}`}
            >
              <GithubMark className="h-4 w-4" />
              <span>GitHub</span>
            </a>
            <a
              href={LINKS.releases}
              target="_blank"
              rel="noopener noreferrer"
              className={`inline-flex h-9 items-center gap-1.5 rounded-full bg-ink px-4 text-[13px] font-medium text-white shadow-[0_2px_6px_rgba(17,17,19,0.18)] transition-colors hover:bg-[#26262b] active:scale-[0.98] ${FOCUS_RING}`}
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Download for Mac
            </a>
            <button
              type="button"
              onClick={() => setMobileOpen((open) => !open)}
              className={`flex h-10 w-10 items-center justify-center rounded-full text-zinc-600 transition-colors hover:bg-black/[0.04] hover:text-ink lg:hidden ${FOCUS_RING}`}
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
            className="overflow-hidden border-t border-line bg-paper/95 backdrop-blur-xl lg:hidden"
          >
            <div className="mx-auto flex max-w-6xl flex-col gap-0.5 px-5 py-4 sm:px-6">
              {NAV_LINKS.map((link) => (
                <button
                  key={link.id}
                  type="button"
                  onClick={() => {
                    scrollToSection(link.id);
                    setMobileOpen(false);
                  }}
                  className="flex min-h-11 items-center rounded-lg px-3 py-2.5 text-left text-[15px] font-medium text-zinc-700 transition-colors hover:bg-black/[0.04] hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                >
                  {link.label}
                  {link.isNew && <NewBadge />}
                </button>
              ))}
              <div className="my-2 h-px bg-line" />
              <a
                href={LINKS.repo}
                target="_blank"
                rel="noopener noreferrer"
                onClick={() => setMobileOpen(false)}
                className="flex min-h-11 items-center gap-2 rounded-lg px-3 py-2.5 text-[15px] font-medium text-zinc-700 transition-colors hover:bg-black/[0.04] hover:text-ink"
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
