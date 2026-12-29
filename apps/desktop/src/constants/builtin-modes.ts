/**
 * Hardcoded built-in LLM transformations.
 *
 * These modes are always available in the UI regardless of what the backend
 * API returns. In production builds the backend DB may not have them seeded
 * correctly, so the frontend guarantees their presence by merging these
 * defaults with whatever the API responds.
 */

import type { LLMMode } from "@/types/api";

/** Built-in mode id for spoken questions that paste an LLM answer. */
export const ASK_AI_MODE_ID = "ask_ai";

/** The built-in modes that ship with every Ground Control installation. */
export const BUILTIN_MODES: readonly LLMMode[] = [
  {
    id: "voice_agent",
    name: "Ground Control Voice Agent",
    emoji: "🎙️",
    // Unused: the agent's personality is the system prompt in the voice_agent settings.
    prompt_template: "{text}",
    is_builtin: true,
    is_favourite: false,
    is_pinned: false,
    sort_order: -1,
    is_active: false,
  },
  {
    id: "default",
    name: "Default",
    emoji: "📝",
    prompt_template:
      "Edit speech into clean writing. Remove filler words, fix grammar and punctuation. " +
      "Preserve names, numbers and meaning. Output only the edited text.\n\n" +
      "Input: uh the build is on thursday sorry i mean friday at three pm\n" +
      "Output: The build is on Friday at 3 pm.\n\nInput: {text}\nOutput:",
    is_builtin: true,
    is_favourite: false,
    is_pinned: true,
    sort_order: 0,
    is_active: true,
  },
  {
    id: "professional",
    name: "Professional",
    emoji: "💼",
    prompt_template:
      "Rewrite in a concise professional tone. Keep every fact and the meaning. " +
      "Never add a greeting, sign-off or placeholder.\n\n" +
      "Input: hey can you send me the report tomorrow\n" +
      "Output: Please send me the report tomorrow.\n\nInput: {text}\nOutput:",
    is_builtin: true,
    is_favourite: false,
    is_pinned: true,
    sort_order: 1,
    is_active: false,
  },
  {
    id: "friendly",
    name: "Friendly",
    emoji: "😊",
    prompt_template:
      "Rewrite in a warm, friendly tone. Keep every fact. Do not invent details.\n\n" +
      "Input: the build failed again please look at the logs\n" +
      "Output: The build failed again. Could you take a look at the logs when you get a chance?\n\n" +
      "Input: {text}\nOutput:",
    is_builtin: true,
    is_favourite: false,
    is_pinned: true,
    sort_order: 2,
    is_active: false,
  },
  {
    id: "casual",
    name: "Casual",
    emoji: "🎯",
    prompt_template:
      "Rewrite casually. Use contractions. Keep every fact. Do not invent details.\n\n" +
      "Input: we should move the meeting to friday afternoon\n" +
      "Output: We should move the meeting to Friday afternoon.\n\nInput: {text}\nOutput:",
    is_builtin: true,
    is_favourite: false,
    is_pinned: true,
    sort_order: 3,
    is_active: false,
  },
  {
    id: "technical",
    name: "Technical",
    emoji: "⚙️",
    prompt_template:
      "Rewrite as clear technical writing. Preserve terms and facts. Do not explain or add details.\n\n" +
      "Input: the api gave a 500 because the jwt expired\n" +
      "Output: The API returned a 500 error because the JWT expired.\n\n" +
      "Input: {text}\nOutput:",
    is_builtin: true,
    is_favourite: false,
    is_pinned: true,
    sort_order: 4,
    is_active: false,
  },
  {
    id: "ask_ai",
    name: "Ask AI",
    emoji: "🤖",
    prompt_template:
      "You are a helpful assistant. The user will ask a question or give an instruction " +
      "via voice. If context is provided below, use it to inform your answer. " +
      "If no context is provided, answer the question directly.\n\n" +
      "IMPORTANT: Respond in plain text only, unless the user explicitly asks for " +
      "markdown, code, or formatted output. No markdown, no formatting, no code blocks " +
      "unless requested.\n\nContext:\n{text}\n\nUser question:\n{instruction}",
    is_builtin: true,
    is_favourite: false,
    is_pinned: false,
    sort_order: 5,
    is_active: false,
  },
] as const;

/** Set of built-in mode IDs for fast lookup. */
export const BUILTIN_MODE_IDS = new Set(BUILTIN_MODES.map((m) => m.id));

/**
 * Merge backend API modes with hardcoded built-in defaults.
 *
 * - Built-in modes are always present. If the backend returns a built-in mode,
 *   the backend version wins (preserving user changes like favourite/pin state).
 * - Custom (non-built-in) modes from the backend are appended after built-ins.
 * - If `apiModes` is empty or undefined, returns the hardcoded defaults.
 */
export function mergeWithBuiltinModes(
  apiModes: readonly LLMMode[] | undefined,
  activeModeId: string | undefined,
): LLMMode[] {
  if (!apiModes || apiModes.length === 0) {
    // No API data - return hardcoded defaults with "default" as active
    return BUILTIN_MODES.map((m) => ({
      ...m,
      is_active: m.id === (activeModeId ?? "default"),
    }));
  }

  // Index API modes by id for fast lookup
  const apiModeMap = new Map(apiModes.map((m) => [m.id, m]));

  // Start with built-in modes - prefer API version if available
  const merged: LLMMode[] = BUILTIN_MODES.map((builtin) => {
    const fromApi = apiModeMap.get(builtin.id);
    return fromApi ? { ...fromApi } : { ...builtin, is_active: builtin.id === activeModeId };
  });

  // Append any custom (non-built-in) modes from the API
  for (const mode of apiModes) {
    if (!BUILTIN_MODE_IDS.has(mode.id)) {
      merged.push(mode);
    }
  }

  return merged;
}

