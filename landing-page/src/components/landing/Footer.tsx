/**
 * Footer: brand mark, repository links, license note and author credit.
 */
import { Scale } from "lucide-react";

import { LINKS, assetUrl } from "../../lib/constants";
import { GithubMark } from "../ui/GithubMark";

const FOOTER_LINKS = [
  { label: "Releases", href: LINKS.releases },
  { label: "Issues", href: LINKS.issues },
  { label: "Documentation", href: LINKS.readme },
  { label: "Changelog", href: LINKS.changelog },
] as const;

/** Site footer with repository links, license badge and author credit. */
export function Footer() {
  return (
    <footer className="border-t border-line px-6 pb-10 pt-14">
      <div className="mx-auto max-w-6xl">
        <div className="mb-12 grid grid-cols-1 gap-10 sm:grid-cols-[1.3fr_1fr_1fr]">
          <div className="flex flex-col gap-4">
            <a
              href="/"
              className="flex w-fit items-center gap-2.5 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              aria-label="Ground Control home"
            >
              <img
                src={assetUrl("logo.png")}
                alt=""
                className="h-7 w-7 rounded-[9px] object-contain shadow-[0_2px_6px_rgba(17,17,19,0.16)] ring-1 ring-black/5"
              />
              <span className="font-display text-[17px] font-semibold leading-none tracking-[-0.035em] text-ink">
                Ground Control
              </span>
            </a>
            <p className="max-w-[230px] text-[13px] leading-relaxed text-zinc-500">
              Speak, type and talk to AI on your Mac. Everything stays on your computer. Free and open
              source under the MIT license.
            </p>
            <p className="max-w-[230px] text-[12px] leading-relaxed text-zinc-400">
              Built for Apple silicon. Windows support is coming soon.
            </p>
            <div className="mt-1 inline-flex w-fit items-center gap-1.5 rounded-full border border-line bg-white px-2.5 py-1">
              <Scale className="h-3 w-3 text-zinc-500" aria-hidden="true" />
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-zinc-500">
                MIT License
              </span>
            </div>
          </div>

          <nav aria-label="Repository" className="flex flex-col gap-3">
            <p className="mb-1 font-mono text-[10px] uppercase tracking-[0.18em] text-zinc-400">
              Repository
            </p>
            <a
              href={LINKS.repo}
              target="_blank"
              rel="noopener noreferrer"
              className="flex w-fit items-center gap-2 text-[13px] text-zinc-600 transition-colors hover:text-ink"
            >
              <GithubMark className="h-4 w-4" />
              GitHub
            </a>
            {FOOTER_LINKS.map((link) => (
              <a
                key={link.label}
                href={link.href}
                target="_blank"
                rel="noopener noreferrer"
                className="w-fit text-[13px] text-zinc-600 transition-colors hover:text-ink"
              >
                {link.label}
              </a>
            ))}
          </nav>

          <div className="flex flex-col gap-3">
            <p className="mb-1 font-mono text-[10px] uppercase tracking-[0.18em] text-zinc-400">
              Open source
            </p>
            <a
              href="https://github.com/GautamVhavle"
              target="_blank"
              rel="noopener noreferrer"
              className="w-fit text-[13px] font-medium text-zinc-800 transition-colors hover:text-accent"
            >
              Gautam Vhavle
            </a>
            <p className="max-w-[220px] text-[13px] leading-relaxed text-zinc-500">
              Built in the open. Audit it, fork it, contribute - issues and pull requests are
              welcome.
            </p>
            <a
              href={`${LINKS.repo}/blob/main/docs/CONTRIBUTING.md`}
              target="_blank"
              rel="noopener noreferrer"
              className="w-fit text-[13px] text-zinc-600 transition-colors hover:text-ink"
            >
              Contributing guide
            </a>
          </div>
        </div>

        <div className="flex flex-col items-center justify-between gap-2 border-t border-line pt-6 text-[11px] text-zinc-400 sm:flex-row">
          <p>© {new Date().getFullYear()} Gautam Vhavle · Ground Control</p>
          <a
            href={LINKS.license}
            target="_blank"
            rel="noopener noreferrer"
            className="transition-colors hover:text-zinc-700"
          >
            MIT License
          </a>
        </div>
      </div>
    </footer>
  );
}
