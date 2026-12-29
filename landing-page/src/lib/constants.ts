/**
 * Static content data shared by the landing page and the pitch deck.
 * Keeping content separate from components makes it easy to edit copy.
 */

/** Release a visitor downloads today. Bump together with the desktop app. */
export const APP_VERSION = "1.2.0";

/** Canonical external links used across the site. */
export const LINKS = {
  repo: "https://github.com/GautamVhavle/Ground-Control",
  releases: "https://github.com/GautamVhavle/Ground-Control/releases",
  issues: "https://github.com/GautamVhavle/Ground-Control/issues",
  readme: "https://github.com/GautamVhavle/Ground-Control#readme",
  changelog: "https://github.com/GautamVhavle/Ground-Control/blob/main/CHANGELOG.md",
  license: "https://github.com/GautamVhavle/Ground-Control/blob/main/LICENSE",
} as const;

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
  { name: "Phonon 2.5", size: "177 MB", speed: "Fastest", quality: "Best English", speedStars: 5 },
  { name: "Whisper Tiny", size: "78 MB", speed: "Blazing", quality: "Good", speedStars: 5 },
  { name: "Whisper Base", size: "148 MB", speed: "Very fast", quality: "Better", speedStars: 4 },
  { name: "Whisper Small", size: "486 MB", speed: "Fast", quality: "Great multilingual", speedStars: 3 },
];

export interface LLMProvider {
  name: string;
  type: string;
  desc: string;
}

export const LLM_PROVIDERS: LLMProvider[] = [
  { name: "OpenCode Go", type: "Subscription", desc: "Pick from the live OpenCode Go model catalog" },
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
