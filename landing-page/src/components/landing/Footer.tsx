import { ArrowUpRight, Scale } from "lucide-react";
import type { ReactNode } from "react";

import { APP_VERSION, LINKS, assetUrl, sitePath } from "../../lib/constants";
import { GithubMark } from "../ui/GithubMark";

const PRODUCT_LINKS = [
  { label: "Dictate", href: "#dictate" },
  { label: "Modes", href: "#modes" },
  { label: "Voice Agent", href: "#voice" },
  { label: "Browser demo", href: sitePath("demo") },
  { label: "Privacy", href: sitePath("privacy") },
] as const;

const OPEN_SOURCE_LINKS = [
  { label: "Documentation", href: sitePath("docs") },
  { label: "Changelog", href: sitePath("changelog") },
  { label: "Roadmap", href: sitePath("roadmap") },
  { label: "Community", href: sitePath("community") },
] as const;

function FooterLink({
  href,
  children,
  external = false,
}: {
  href: string;
  children: ReactNode;
  external?: boolean;
}) {
  return (
    <a
      href={href}
      {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}
      className="group flex w-fit items-center gap-1.5 text-[13px] text-zinc-600 transition-colors hover:text-accent"
    >
      {children}
      {external && (
        <ArrowUpRight
          className="h-3 w-3 opacity-0 transition-opacity group-hover:opacity-100"
          aria-hidden="true"
        />
      )}
    </a>
  );
}

/** Site footer for the product and open-source resources. */
export function Footer() {
  return (
    <footer className="border-t border-line px-5 pb-10 pt-14 sm:px-7 sm:pt-16">
      <div className="mx-auto max-w-7xl">
        <div className="grid gap-10 border-b border-line pb-12 sm:grid-cols-2 lg:grid-cols-[1.45fr_0.7fr_0.85fr_0.85fr]">
          <div className="flex max-w-sm flex-col gap-4">
            <a
              href={sitePath()}
              className="flex w-fit items-center gap-2.5 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              aria-label="Ground Control home"
            >
              <img
                src={assetUrl("logo.png")}
                alt=""
                className="h-8 w-8 rounded-[10px] object-contain shadow-[0_3px_12px_rgba(21,94,239,0.18)] ring-1 ring-black/5"
              />
              <span className="font-display text-lg font-semibold leading-none tracking-[-0.04em] text-ink">
                Ground Control
              </span>
            </a>
            <p className="text-sm leading-6 text-zinc-600">
              A local-first voice layer for your Mac. Speak naturally, get clean writing in any app,
              and ask for a spoken answer without handing your words to a cloud account.
            </p>
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-white px-3 py-1.5 font-mono text-[9px] uppercase tracking-[0.12em] text-zinc-500">
                <Scale className="h-3 w-3 text-accent" aria-hidden="true" />
                MIT License
              </span>
              <span className="rounded-full border border-line bg-white px-3 py-1.5 font-mono text-[9px] uppercase tracking-[0.12em] text-zinc-500">
                v{APP_VERSION}
              </span>
            </div>
          </div>

          <nav aria-label="Product" className="flex flex-col gap-3">
            <p className="mb-1 font-mono text-[10px] uppercase tracking-[0.18em] text-zinc-400">
              Product
            </p>
            {PRODUCT_LINKS.map((link) => (
              <FooterLink key={link.label} href={link.href}>
                {link.label}
              </FooterLink>
            ))}
          </nav>

          <nav aria-label="Open source" className="flex flex-col gap-3">
            <p className="mb-1 font-mono text-[10px] uppercase tracking-[0.18em] text-zinc-400">
              Open source
            </p>
            {OPEN_SOURCE_LINKS.map((link) => (
              <FooterLink key={link.label} href={link.href}>
                {link.label}
              </FooterLink>
            ))}
          </nav>

          <div className="flex flex-col gap-3">
            <p className="mb-1 font-mono text-[10px] uppercase tracking-[0.18em] text-zinc-400">
              Repository
            </p>
            <FooterLink href={LINKS.repo} external>
              <GithubMark className="h-4 w-4" /> GitHub
            </FooterLink>
            <FooterLink href={LINKS.releases} external>
              Releases
            </FooterLink>
            <FooterLink href={LINKS.issues} external>
              Issues
            </FooterLink>
            <FooterLink href={LINKS.license} external>
              License
            </FooterLink>
          </div>
        </div>

        <div className="flex flex-col items-center justify-between gap-2 pt-6 text-[11px] text-zinc-400 sm:flex-row">
          <p>© {new Date().getFullYear()} Gautam Vhavle · Ground Control</p>
          <p>Built in the open. Made for Apple silicon.</p>
        </div>
      </div>
    </footer>
  );
}
