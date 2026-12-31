import { AnimatePresence, motion, useMotionValueEvent, useScroll } from "framer-motion";
import { ArrowUpRight, Download, Menu, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { APP_VERSION, LINKS, sitePath } from "../../lib/constants";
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

/** Sticky light header with native fragment links and an accessible mobile disclosure. */
export function Header() {
  const { scrollY } = useScroll();
  const [scrolled, setScrolled] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const headerRef = useRef<HTMLElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);

  useMotionValueEvent(scrollY, "change", (latest) => setScrolled(latest > 16));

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
          href={sitePath()}
          className="gc-brand"
          aria-label="Ground Control home"
        >
          <img src={sitePath("logo.png")} alt="" width="32" height="32" />
          <span className="gc-brand-name">Ground Control</span>
        </a>

        <nav aria-label="Sections" className="gc-desktop-nav">
          {NAV_LINKS.map((link) => (
            <a key={link.id} href={`#${link.id}`}>
              {link.label}
            </a>
          ))}
        </nav>

        <div className="gc-header-actions">
          <a
            href={MAC_RELEASE_URL}
            className="gc-button gc-button--ink gc-header-cta"
          >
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
            aria-controls="mobile-nav"
          >
            {mobileOpen ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
          </button>
        </div>
      </div>

      <AnimatePresence>
        {mobileOpen && (
          <motion.nav
            id="mobile-nav"
            aria-label="Sections"
            className="gc-mobile-nav"
            inert={!mobileOpen ? true : undefined}
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0, transition: { duration: 0.14, ease: EASE_OUT } }}
            transition={{ duration: 0.18, ease: EASE_OUT }}
          >
            <div className="gc-mobile-nav-inner">
              {NAV_LINKS.map((link) => (
                <a key={link.id} href={`#${link.id}`} onClick={closeMenu}>
                  {link.label}
                </a>
              ))}
              <span className="gc-mobile-nav-rule" aria-hidden="true" />
              <a href={sitePath("docs")} onClick={closeMenu}>
                Docs &amp; guides <ArrowUpRight aria-hidden="true" />
              </a>
              <a href={LINKS.repo} onClick={closeMenu} rel="noreferrer">
                <GithubMark className="gc-mobile-github" />
                GitHub
              </a>
              <p className="gc-mobile-version">Ground Control v{APP_VERSION}</p>
            </div>
          </motion.nav>
        )}
      </AnimatePresence>
    </header>
  );
}
