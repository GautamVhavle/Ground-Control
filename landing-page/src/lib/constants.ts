/**
 * Static content data shared by the landing page and the pitch deck.
 * Keeping content separate from components makes it easy to edit copy.
 */

/** Release a visitor downloads today. Bump together with the desktop app. */
export const APP_VERSION = "1.8.1";

/** Canonical external links used across the site. */
export const LINKS = {
  repo: "https://github.com/GautamVhavle/Ground-Control",
  releases: "https://github.com/GautamVhavle/Ground-Control/releases",
  issues: "https://github.com/GautamVhavle/Ground-Control/issues",
  readme: "https://github.com/GautamVhavle/Ground-Control#readme",
  changelog: "https://github.com/GautamVhavle/Ground-Control/blob/main/CHANGELOG.md",
  license: "https://github.com/GautamVhavle/Ground-Control/blob/main/LICENSE",
  contributing: "https://github.com/GautamVhavle/Ground-Control/blob/main/docs/CONTRIBUTING.md",
  conduct: "https://github.com/GautamVhavle/Ground-Control/blob/main/CODE_OF_CONDUCT.md",
  security: "https://github.com/GautamVhavle/Ground-Control/blob/main/SECURITY.md",
  architecture: "https://github.com/GautamVhavle/Ground-Control/blob/main/docs/ARCHITECTURE.md",
} as const;

/** Site-relative URL that keeps links correct under both localhost and GitHub Pages. */
export function sitePath(path = ""): string {
  const base = import.meta.env.BASE_URL.replace(/\/$/, "");
  const cleanPath = path.replace(/^\/+/, "");
  return cleanPath ? `${base}/${cleanPath}` : `${base}/`;
}

/** Current application route with the configured deployment base removed. */
export function currentRoute(): string {
  const base = import.meta.env.BASE_URL.replace(/\/$/, "");
  let path = window.location.pathname;

  if (base && path.startsWith(base)) path = path.slice(base.length);
  const cleanPath = path.replace(/^\/+|\/+$/g, "");
  return cleanPath ? `/${cleanPath}` : "/";
}

/** Resolve a file in `public/` against the configured Vite base URL. */
export function assetUrl(file: string): string {
  const base = import.meta.env.BASE_URL;
  return `${base.endsWith("/") ? base : `${base}/`}${file}`;
}

export interface WhisperModel {
  name: string;
  size: string;
  speed: string;
  quality: string;
  speedStars: number;
}

/** Recommended speech models downloaded on demand. Phonon 2.5 English is the default. */
export const WHISPER_MODELS: WhisperModel[] = [
  {
    name: "Phonon 2.5 English",
    size: "177 MB",
    speed: "Fastest",
    quality: "Best English",
    speedStars: 5,
  },
  {
    name: "Phonon 2.5 Multilingual",
    size: "177 MB",
    speed: "Very fast",
    quality: "25 languages",
    speedStars: 5,
  },
  {
    name: "TinyASR English, Russian & Ukrainian",
    size: "38 MB",
    speed: "Fast CPU",
    quality: "Compact multilingual",
    speedStars: 4,
  },
  {
    name: "Whisper Large v3 Turbo",
    size: "1.6 GB",
    speed: "Fast",
    quality: "Best multilingual",
    speedStars: 3,
  },
  {
    name: "Whisper Small",
    size: "486 MB",
    speed: "Fast",
    quality: "Compact multilingual",
    speedStars: 3,
  },
];

export interface LLMProvider {
  name: string;
  type: string;
  desc: string;
}

export const LLM_PROVIDERS: LLMProvider[] = [
  {
    name: "OpenCode Go",
    type: "Subscription",
    desc: "Pick from the live OpenCode Go model catalog",
  },
  { name: "OpenAI", type: "Remote API", desc: "Connect GPT models with an official API key" },
  { name: "Anthropic", type: "Remote API", desc: "Connect Claude through the Messages API" },
  { name: "Ollama", type: "Local Server", desc: "Run Ollama on your Mac and pick any model" },
  { name: "LM Studio", type: "Local Server", desc: "Run LM Studio locally with any GGUF model" },
  { name: "llama.cpp", type: "Fully Local", desc: "Point at a local llama.cpp server" },
  {
    name: "Azure OpenAI",
    type: "Remote API",
    desc: "Your company endpoint, key and deployment",
  },
  {
    name: "OpenAI-Compatible",
    type: "Remote API",
    desc: "Any API that follows the OpenAI spec",
  },
];
