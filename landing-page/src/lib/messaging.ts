/**
 * Central messaging constants shared by the landing page and the pitch deck.
 * Single source of truth so the same claim never drifts between sections.
 */

// ─────────────────────────────────────────────────────────────────────────
// CORE CLAIMS
// ─────────────────────────────────────────────────────────────────────────

export const SPEED_CLAIM = {
  multiplier: 3,
  speakingWPM: 120,
  typingWPM: 40,
  claim: "Speaking is 3× faster than typing",
  explanation: "Based on natural speaking speed (120 WPM) vs average typing speed (40 WPM)",
} as const;

/** The one honest sentence about where data goes. Used wherever privacy is claimed. */
export const PRIVACY_PROMISE =
  "Speech, voice and history always stay on your Mac. With a local AI, the thinking does too.";

// ─────────────────────────────────────────────────────────────────────────
// ALWAYS-ON / SYSTEM TRAY (pitch deck)
// ─────────────────────────────────────────────────────────────────────────

export const ALWAYS_ON_FEATURE = {
  title: "Always On, Never In The Way",
  subtitle: "Runs in the background. Always ready at your hotkey.",
  features: [
    "Lives quietly in the system tray",
    "Never steals focus from your work",
    "Hotkeys you can change",
    "Optional: start at login",
    "Tray menu for quick access",
  ],
  description:
    "You don't open Ground Control, it is just there. Set it up once, then hold your hotkey whenever you want to speak.",
} as const;

// ─────────────────────────────────────────────────────────────────────────
// BUILT-IN TRANSFORMATIONS (pitch deck)
// ─────────────────────────────────────────────────────────────────────────

export const TRANSFORMATIONS_FEATURE = {
  title: "Built-in Transformations + Custom Prompts",
  subtitle: "Clean up, change tone, Ask AI, or write your own.",

  builtIn: [
    {
      id: "default",
      name: "Default",
      emoji: "✨",
      color: "#a78bfa",
      description: "Fixes grammar, punctuation and filler words",
      example: {
        input: "hey can you help me with the code were getting errors",
        output: "Hey, can you help me with the code? We're getting errors.",
      },
    },
    {
      id: "professional",
      name: "Professional",
      emoji: "💼",
      color: "#60a5fa",
      description: "Clear, formal business tone",
      example: {
        input: "lets sync up on the quarterly results",
        output: "Let's meet to review the quarterly results.",
      },
    },
    {
      id: "technical",
      name: "Technical",
      emoji: "⚙️",
      color: "#34d399",
      description: "Keeps technical terms exact, fixes grammar only",
      example: {
        input: "the cuda runtime issues is blocking our docker build",
        output: "The CUDA runtime issue is blocking our Docker build.",
      },
    },
    {
      id: "ask_ai",
      name: "Ask AI 🤖",
      emoji: "🤖",
      color: "#f59e0b",
      description: "Treats what you say as a question and answers it",
      example: {
        input: "what's the issue with this code fragment",
        output: "The issue is that you're iterating over a dict without using .items()...",
      },
    },
  ],

  custom: {
    description: "Need something else? Write your own mode with a short prompt.",
  },
} as const;

// ─────────────────────────────────────────────────────────────────────────
// TRANSLATION (pitch deck)
// ─────────────────────────────────────────────────────────────────────────

export const TRANSLATION_FEATURE = {
  example: {
    inputLanguage: "English",
    content: "the weather is nice today",
    selectedLanguage: "German",
    output: "Das Wetter ist heute schön.",
  },
  note: "Translation uses any configured AI model (local or remote).",
} as const;
