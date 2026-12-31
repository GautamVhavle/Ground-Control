// Static route shells for GitHub Pages: each public path serves the Vite app shell.
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";

const routes = [
  {
    path: "docs",
    title: "Docs | Ground Control",
    description:
      "Set up Ground Control, understand its local-first modes, and build the open-source Mac app from source.",
  },
  {
    path: "changelog",
    title: "Changelog | Ground Control",
    description:
      "Follow Ground Control releases, new capabilities, local engine improvements, and verified fixes.",
  },
  {
    path: "roadmap",
    title: "Roadmap | Ground Control",
    description:
      "See what Ground Control has shipped and the work planned next for macOS, extensibility, and distribution.",
  },
  {
    path: "community",
    title: "Community | Ground Control",
    description:
      "Report bugs, improve docs, add engines, and contribute focused changes to Ground Control.",
  },
  {
    path: "privacy",
    title: "Privacy | Ground Control",
    description:
      "Trace what stays on your Mac, what can use the network, and where Ground Control stores your data.",
  },
  {
    path: "pitchdeck",
    title: "Pitch deck | Ground Control",
    description: "The Ground Control story: a fast, private, local-first voice layer for Mac.",
  },
  {
    path: "demo",
    title: "Browser Demo | Ground Control",
    description:
      "Try local speech recognition in your browser with Phonon-2 Web and Ground Control's private dashboard experience.",
  },
];

const source = readFileSync("dist/index.html", "utf8");
const canonicalBase = "https://gautamvhavle.github.io/Ground-Control/";

for (const route of routes) {
  const url = `${canonicalBase}${route.path}/`;
  const html = source
    .replace(/<title>[^<]*<\/title>/, `<title>${route.title}</title>`)
    .replace(
      /(<meta\s+name="description"\s+content=")[^"]*("\s*\/>)/,
      `$1${route.description}$2`,
    )
    .replace(/(<link rel="canonical" href=")[^"]*("\s*\/>)/, `$1${url}$2`)
    .replace(/(<meta property="og:title" content=")[^"]*("\s*\/>)/, `$1${route.title}$2`)
    .replace(/(<meta property="og:description"\s+content=")[^"]*("\s*\/>)/, `$1${route.description}$2`)
    .replace(/(<meta property="og:url" content=")[^"]*("\s*\/>)/, `$1${url}$2`)
    .replace(/(<meta name="twitter:title" content=")[^"]*("\s*\/>)/, `$1${route.title}$2`)
    .replace(
      /(<meta\s+name="twitter:description"\s+content=")[^"]*("\s*\/>)/,
      `$1${route.description}$2`,
    );

  mkdirSync(`dist/${route.path}`, { recursive: true });
  writeFileSync(`dist/${route.path}/index.html`, html);
}

// Unknown paths still boot the client router instead of showing a blank Pages 404.
copyFileSync("dist/index.html", "dist/404.html");
