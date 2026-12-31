import { APP_VERSION, LINKS, assetUrl, sitePath } from "../../lib/constants";

interface FooterLinkItem {
  label: string;
  href: string;
}

const PRODUCT_LINKS: readonly FooterLinkItem[] = [
  { label: "Dictation", href: "#dictate" },
  { label: "Modes", href: "#modes" },
  { label: "Voice", href: "#voice" },
  { label: "Browser demo", href: sitePath("demo") },
  { label: "Privacy details", href: sitePath("privacy") },
];

const PROJECT_LINKS: readonly FooterLinkItem[] = [
  { label: "Docs", href: sitePath("docs") },
  { label: "GitHub", href: LINKS.repo },
  { label: "Releases", href: LINKS.releases },
  { label: "Issues", href: LINKS.issues },
  { label: "Roadmap", href: sitePath("roadmap") },
  { label: "Community", href: sitePath("community") },
  { label: "License", href: LINKS.license },
];

function FooterLink({ item }: { item: FooterLinkItem }) {
  const external = item.href.startsWith("https://");
  return (
    <a
      href={item.href}
      {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}
    >
      {item.label}
    </a>
  );
}

/** Homepage-only footer. Resource pages keep using the shared Footer component. */
export function LandingFooter() {
  return (
    <footer className="gc-footer">
      <div className="gc-container">
        <div className="gc-footer-main">
          <div className="gc-footer-brand">
            <a href={sitePath()} className="gc-footer-home" aria-label="Ground Control home">
              <img src={assetUrl("logo.png")} alt="" width="32" height="32" />
              <span>Ground Control</span>
            </a>
            <p>Open-source dictation for Mac</p>
            <div className="gc-footer-meta">
              <a href={sitePath("changelog")}>v{APP_VERSION}</a>
              <a href={LINKS.license}>MIT license</a>
            </div>
          </div>

          <nav aria-label="Product" className="gc-footer-column">
            <h2>Product</h2>
            {PRODUCT_LINKS.map((item) => (
              <FooterLink key={item.label} item={item} />
            ))}
          </nav>

          <nav aria-label="Project" className="gc-footer-column">
            <h2>Project</h2>
            {PROJECT_LINKS.map((item) => (
              <FooterLink key={item.label} item={item} />
            ))}
          </nav>
        </div>

        <div className="gc-footer-bottom">
          <p>© 2026 Gautam Vhavle · Ground Control</p>
          <p>Built in the open for Apple silicon.</p>
        </div>
      </div>
    </footer>
  );
}
