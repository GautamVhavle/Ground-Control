/** Curated OpenAI-compatible and native providers shown in the AI Provider page. */

export interface ProviderPreset {
  key: string;
  name: string;
  backendProvider: string;
  baseUrl: string;
  logo?: string;
  description: string;
  apiKeyUrl?: string;
  local?: boolean;
  requiresUrl?: boolean;
}

export const PROVIDER_PRESETS: readonly ProviderPreset[] = [
  {
    key: "opencode-go",
    name: "OpenCode Go",
    backendProvider: "opencode_go",
    baseUrl: "https://opencode.ai/inference/go/openai/v1",
    logo: "/providers/opencode.svg",
    description: "Models included with an OpenCode Go subscription.",
    apiKeyUrl: "https://opencode.ai/console/go#api",
  },
  {
    key: "openai",
    name: "OpenAI",
    backendProvider: "openai_compatible",
    baseUrl: "https://api.openai.com/v1",
    logo: "/providers/openai.svg",
    description: "GPT models through the official OpenAI API.",
    apiKeyUrl: "https://platform.openai.com/api-keys",
  },
  {
    key: "anthropic",
    name: "Anthropic",
    backendProvider: "anthropic",
    baseUrl: "https://api.anthropic.com",
    logo: "/providers/anthropic.svg",
    description: "Claude models through the native Messages API.",
    apiKeyUrl: "https://console.anthropic.com/settings/keys",
  },
  {
    key: "gemini",
    name: "Google Gemini",
    backendProvider: "openai_compatible",
    baseUrl: "https://generativelanguage.googleapis.com/v1beta/openai",
    logo: "/providers/gemini.svg",
    description: "Gemini through Google's OpenAI-compatible endpoint.",
    apiKeyUrl: "https://aistudio.google.com/app/apikey",
  },
  {
    key: "xai",
    name: "xAI",
    backendProvider: "openai_compatible",
    baseUrl: "https://api.x.ai/v1",
    logo: "/providers/xai.svg",
    description: "Grok models from xAI.",
    apiKeyUrl: "https://console.x.ai",
  },
  {
    key: "groq",
    name: "Groq",
    backendProvider: "openai_compatible",
    baseUrl: "https://api.groq.com/openai/v1",
    logo: "/providers/groq.svg",
    description: "Very fast inference for open-weight models.",
    apiKeyUrl: "https://console.groq.com/keys",
  },
  {
    key: "mistral",
    name: "Mistral AI",
    backendProvider: "openai_compatible",
    baseUrl: "https://api.mistral.ai/v1",
    logo: "/providers/mistral.svg",
    description: "Mistral and Codestral models.",
    apiKeyUrl: "https://console.mistral.ai/api-keys",
  },
  {
    key: "deepseek",
    name: "DeepSeek",
    backendProvider: "openai_compatible",
    baseUrl: "https://api.deepseek.com/v1",
    logo: "/providers/deepseek.svg",
    description: "DeepSeek chat and reasoning models.",
    apiKeyUrl: "https://platform.deepseek.com/api_keys",
  },
  {
    key: "openrouter",
    name: "OpenRouter",
    backendProvider: "openai_compatible",
    baseUrl: "https://openrouter.ai/api/v1",
    logo: "/providers/openrouter.svg",
    description: "One key for models from many providers.",
    apiKeyUrl: "https://openrouter.ai/settings/keys",
  },
  {
    key: "together",
    name: "Together AI",
    backendProvider: "openai_compatible",
    baseUrl: "https://api.together.xyz/v1",
    logo: "/providers/together.svg",
    description: "Open models hosted by Together.",
    apiKeyUrl: "https://api.together.ai/settings/api-keys",
  },
  {
    key: "ollama",
    name: "Ollama",
    backendProvider: "ollama",
    baseUrl: "http://localhost:11434",
    logo: "/providers/ollama.svg",
    description: "Local models served by Ollama.",
    local: true,
  },
  {
    key: "lm-studio",
    name: "LM Studio",
    backendProvider: "lm_studio",
    baseUrl: "http://localhost:1234",
    logo: "/providers/lmstudio.svg",
    description: "Local models served by LM Studio.",
    local: true,
  },
  {
    key: "azure",
    name: "Azure OpenAI",
    backendProvider: "azure_openai",
    baseUrl: "",
    logo: "/providers/azure.svg",
    description: "Azure-hosted OpenAI deployments.",
    apiKeyUrl: "https://portal.azure.com",
  },
  {
    key: "llama-cpp",
    name: "Local GGUF",
    backendProvider: "llama_cpp",
    baseUrl: "",
    description: "Run a local GGUF file with llama.cpp.",
    local: true,
  },
] as const;

export const DEFAULT_PROVIDER_PRESET = PROVIDER_PRESETS[0] as ProviderPreset;
const LOCAL_PROVIDER_PRESET = PROVIDER_PRESETS.find((preset) => preset.key === "llama-cpp") as ProviderPreset;
const OPENAI_PROVIDER_PRESET = PROVIDER_PRESETS.find((preset) => preset.key === "openai") as ProviderPreset;

export function providerPresetFor(key: string | null, backendProvider: string, baseUrl: string | null): ProviderPreset {
  const direct = PROVIDER_PRESETS.find((preset) => preset.key === key);
  if (direct) return direct;
  const normalized = (baseUrl ?? "").replace(/\/$/, "");
  return (
    PROVIDER_PRESETS.find(
      (preset) =>
        preset.backendProvider === backendProvider &&
        (preset.backendProvider === "anthropic" ||
          preset.backendProvider === "opencode_go" ||
          preset.backendProvider === "azure_openai" ||
          preset.backendProvider === "llama_cpp" ||
          preset.baseUrl.replace(/\/$/, "") === normalized),
    ) ??
    (backendProvider === "openai_compatible" ? OPENAI_PROVIDER_PRESET : LOCAL_PROVIDER_PRESET)
  );
}

/** Whether a general AI provider runs on this computer rather than a hosted service. */
export function isLocalBackendProvider(backendProvider: string | null | undefined): boolean {
  return backendProvider === "ollama" || backendProvider === "lm_studio" || backendProvider === "llama_cpp";
}
