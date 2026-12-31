import { ArrowUp, ArrowUpRight, History, Scale } from "lucide-react";
import { APP_VERSION, LINKS, assetUrl, sitePath } from "../../lib/constants";
import { GithubMark } from "../ui/GithubMark";
import { SignalRibbon } from "./HeroSection";

interface FooterLinkItem {
  label: string;
  href: string;
}

const PRODUCT_LINKS: readonly FooterLinkItem[] = [
  { label: "Dictation", href: "#dictate" },
  { label: "Modes", href: "#modes" },
  { label: "Voice", href: "#voice" },
  { label: "Privacy", href: "#privacy" },
  { label: "FAQ", href: "#faq" },
];

const RESOURCE_LINKS: readonly FooterLinkItem[] = [
  { label: "Docs", href: sitePath("docs") },
  { label: "Browser demo", href: sitePath("demo") },
  { label: "Privacy details", href: sitePath("privacy") },
  { label: "Changelog", href: sitePath("changelog") },
  { label: "Roadmap", href: sitePath("roadmap") },
];

const PROJECT_LINKS: readonly FooterLinkItem[] = [
  { label: "GitHub", href: LINKS.repo },
  { label: "Releases", href: LINKS.releases },
  { label: "Issues", href: LINKS.issues },
  { label: "Community", href: sitePath("community") },
  { label: "License", href: LINKS.license },
];

function FooterLink({ item }: { item: FooterLinkItem }) {
  const external = item.href.startsWith("https://");
  return (
    <a href={item.href}>
      {item.href === LINKS.repo && <GithubMark className="size-4" />}
      {item.label}
      {external && <ArrowUpRight size={14} aria-hidden="true" />}
    </a>
  );
}

/** Homepage-only footer. Resource pages keep using the shared Footer component. */
export function LandingFooter() {
  return (
    <footer className="gc-footer">
      <SignalRibbon />
      <div className="gc-container">
        <div className="gc-footer-main">
          <div className="gc-footer-brand">
            <a href="#main-content" className="gc-brand" aria-label="Ground Control home">
              <img src={assetUrl("logo.png")} alt="" width="32" height="32" />
              <span>Ground Control</span>
            </a>
            <p>Open-source dictation for Mac</p>
            <div className="gc-footer-meta">
              <a href={sitePath("changelog")}>
                <History aria-hidden="true" size={15} />v{APP_VERSION}
              </a>
              <a href={LINKS.license}>
                <Scale aria-hidden="true" size={15} />
                MIT license
              </a>
            </div>
          </div>

          {Object.entries({
            Product: PRODUCT_LINKS,
            Resources: RESOURCE_LINKS,
            Project: PROJECT_LINKS,
          }).map(([name, links]) => (
            <nav key={name} aria-label={name} className="gc-footer-column">
              <h2>{name}</h2>
              {links.map((item) => (
                <FooterLink key={item.label} item={item} />
              ))}
            </nav>
          ))}
        </div>

        <div className="gc-footer-bottom">
          <p>© {new Date().getFullYear()} Gautam Vhavle</p>
          <a href="#main-content">
            Back to top <ArrowUp size={16} aria-hidden="true" />
          </a>
        </div>
      </div>
    </footer>
  );
}
