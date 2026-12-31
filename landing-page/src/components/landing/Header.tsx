import {
  AnimatePresence,
  motion,
  useIsPresent,
  useMotionValueEvent,
  useReducedMotion,
  useScroll,
} from "framer-motion";
import { ArrowUpRight, Download, Menu, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { LINKS, assetUrl, sitePath } from "../../lib/constants";
import { EASE_OUT } from "../../lib/animations";
import { GithubMark } from "../ui/GithubMark";
import { MAC_RELEASE_URL } from "./landingContent";

interface NavLink {
  label: string;
  id: string;
}

const NAV_LINKS: readonly NavLink[] = [
  { label: "Dictation", id: "dictate" },
  { label: "Modes", id: "modes" },
  { label: "Voice", id: "voice" },
  { label: "Privacy", id: "privacy" },
  { label: "FAQ", id: "faq" },
];

const MOBILE_QUERY = "(min-width: 1024px)";

function MenuPanel({ active, close }: { active: string; close: () => void }) {
  const present = useIsPresent();
  const reduced = useReducedMotion();
  return (
    <motion.nav
      id="mobile-nav"
      aria-label="Sections"
      className="gc-mobile-nav"
      inert={!present}
      initial={{ opacity: 0, y: reduced ? 0 : -6 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: reduced ? 0 : -4, transition: { duration: reduced ? 0 : 0.14 } }}
      transition={{ duration: reduced ? 0 : 0.18, ease: EASE_OUT }}
    >
      {NAV_LINKS.map(({ id, label }) => (
        <a
          key={id}
          href={`#${id}`}
          onClick={close}
          aria-current={id === active ? "location" : undefined}
        >
          {label}
        </a>
      ))}
      <a href={sitePath("docs")} onClick={close}>
        Docs &amp; guides <ArrowUpRight size={16} aria-hidden="true" />
      </a>
      <a href={LINKS.repo} onClick={close}>
        GitHub <GithubMark className="size-4" />
      </a>
    </motion.nav>
  );
}

/** Sticky light header with native fragment links and an accessible mobile disclosure. */
export function Header() {
  const { scrollY } = useScroll();
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [active, setActive] = useState("");
  const headerRef = useRef<HTMLElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);

  useMotionValueEvent(scrollY, "change", (latest) => setScrolled(latest > 16));

  // Observe sections crossing the reading line, without rewriting scroll history.
  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") return;
    const sections = Array.from(document.querySelectorAll<HTMLElement>(".gc-home main > section"));
    const observer = new IntersectionObserver(
      () => {
        const current = sections.find((section) => {
          const { top, bottom } = section.getBoundingClientRect();
          return top <= 100 && bottom > 100;
        });
        setActive(current?.id ?? "");
      },
      { rootMargin: "-100px 0px 0px" },
    );
    sections.forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!mobileOpen) return;

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setMobileOpen(false);
      triggerRef.current?.focus();
    };

    const onPointerDown = (event: PointerEvent) => {
      const target = event.target;
      if (target instanceof Node && headerRef.current?.contains(target)) return;
      setMobileOpen(false);
    };

    const media = window.matchMedia?.(MOBILE_QUERY);
    const onMediaChange = (event: MediaQueryListEvent) => {
      if (event.matches) setMobileOpen(false);
    };

    window.addEventListener("keydown", onKeyDown);
    document.addEventListener("pointerdown", onPointerDown);
    media?.addEventListener?.("change", onMediaChange);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("pointerdown", onPointerDown);
      media?.removeEventListener?.("change", onMediaChange);
    };
  }, [mobileOpen]);

  const closeMenu = () => setMobileOpen(false);

  return (
    <header
      ref={headerRef}
      className={`gc-header${scrolled || mobileOpen ? " is-scrolled" : ""}`}
      onBlur={(event) => {
        if (
          mobileOpen &&
          event.relatedTarget instanceof Node &&
          !headerRef.current?.contains(event.relatedTarget)
        ) {
          setMobileOpen(false);
        }
      }}
    >
      <div className="gc-header-inner">
        <a
          href="#main-content"
          onClick={closeMenu}
          className="gc-brand"
          aria-label="Ground Control home"
        >
          <img src={assetUrl("logo.png")} alt="" width="36" height="36" />
          <span className="gc-brand-name">Ground Control</span>
        </a>

        <nav aria-label="Sections" className="gc-desktop-nav">
          {NAV_LINKS.map((link) => (
            <a
              key={link.id}
              href={`#${link.id}`}
              aria-current={active === link.id ? "location" : undefined}
            >
              {link.label}
            </a>
          ))}
        </nav>

        <div className="gc-header-actions">
          <a
            href={LINKS.repo}
            className="gc-source"
            aria-label="Source code on GitHub"
            title="Source code on GitHub"
          >
            <GithubMark className="size-5" />
          </a>
          <a href={MAC_RELEASE_URL} className="gc-button gc-button--ink gc-header-cta">
            <Download aria-hidden="true" />
            Get for Mac
          </a>
          <button
            ref={triggerRef}
            type="button"
            className="gc-menu-trigger"
            onClick={() => setMobileOpen((open) => !open)}
            aria-label={mobileOpen ? "Close menu" : "Open menu"}
            aria-expanded={mobileOpen}
            aria-controls={mobileOpen ? "mobile-nav" : undefined}
          >
            {mobileOpen ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
          </button>
        </div>
      </div>

      <AnimatePresence>
        {mobileOpen && <MenuPanel active={active} close={closeMenu} />}
      </AnimatePresence>
    </header>
  );
}
