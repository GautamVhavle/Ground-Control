/**
 * All 99 language codes supported by Whisper, mapped to their English display names.
 * Source: https://github.com/openai/whisper/blob/main/whisper/tokenizer.py
 * Sorted alphabetically by display name for the language picker.
 */

export interface Language {
  /** ISO 639-1 (or Whisper-specific) code, e.g. "en", "zh". */
  code: string;
  /** Human-readable English name, e.g. "English". */
  name: string;
}

export const WHISPER_LANGUAGES: Language[] = [
  { code: "af", name: "Afrikaans" },
  { code: "am", name: "Amharic" },
  { code: "ar", name: "Arabic" },
  { code: "as", name: "Assamese" },
  { code: "az", name: "Azerbaijani" },
  { code: "ba", name: "Bashkir" },
  { code: "be", name: "Belarusian" },
  { code: "bg", name: "Bulgarian" },
  { code: "bn", name: "Bengali" },
  { code: "bo", name: "Tibetan" },
  { code: "br", name: "Breton" },
  { code: "bs", name: "Bosnian" },
  { code: "ca", name: "Catalan" },
  { code: "cs", name: "Czech" },
  { code: "cy", name: "Welsh" },
  { code: "da", name: "Danish" },
  { code: "de", name: "German" },
  { code: "el", name: "Greek" },
  { code: "en", name: "English" },
  { code: "es", name: "Spanish" },
  { code: "et", name: "Estonian" },
  { code: "eu", name: "Basque" },
  { code: "fa", name: "Persian" },
  { code: "fi", name: "Finnish" },
  { code: "fo", name: "Faroese" },
  { code: "fr", name: "French" },
  { code: "gl", name: "Galician" },
  { code: "gu", name: "Gujarati" },
  { code: "ha", name: "Hausa" },
  { code: "haw", name: "Hawaiian" },
  { code: "he", name: "Hebrew" },
  { code: "hi", name: "Hindi" },
  { code: "hr", name: "Croatian" },
  { code: "ht", name: "Haitian Creole" },
  { code: "hu", name: "Hungarian" },
  { code: "hy", name: "Armenian" },
  { code: "id", name: "Indonesian" },
  { code: "is", name: "Icelandic" },
  { code: "it", name: "Italian" },
  { code: "ja", name: "Japanese" },
  { code: "jw", name: "Javanese" },
  { code: "ka", name: "Georgian" },
  { code: "kk", name: "Kazakh" },
  { code: "km", name: "Khmer" },
  { code: "kn", name: "Kannada" },
  { code: "ko", name: "Korean" },
  { code: "la", name: "Latin" },
  { code: "lb", name: "Luxembourgish" },
  { code: "ln", name: "Lingala" },
  { code: "lo", name: "Lao" },
  { code: "lt", name: "Lithuanian" },
  { code: "lv", name: "Latvian" },
  { code: "mg", name: "Malagasy" },
  { code: "mi", name: "Māori" },
  { code: "mk", name: "Macedonian" },
  { code: "ml", name: "Malayalam" },
  { code: "mn", name: "Mongolian" },
  { code: "mr", name: "Marathi" },
  { code: "ms", name: "Malay" },
  { code: "mt", name: "Maltese" },
  { code: "my", name: "Myanmar" },
  { code: "ne", name: "Nepali" },
  { code: "nl", name: "Dutch" },
  { code: "nn", name: "Nynorsk" },
  { code: "no", name: "Norwegian" },
  { code: "oc", name: "Occitan" },
  { code: "pa", name: "Punjabi" },
  { code: "pl", name: "Polish" },
  { code: "ps", name: "Pashto" },
  { code: "pt", name: "Portuguese" },
  { code: "ro", name: "Romanian" },
  { code: "ru", name: "Russian" },
  { code: "sa", name: "Sanskrit" },
  { code: "sd", name: "Sindhi" },
  { code: "si", name: "Sinhala" },
  { code: "sk", name: "Slovak" },
  { code: "sl", name: "Slovenian" },
  { code: "sn", name: "Shona" },
  { code: "so", name: "Somali" },
  { code: "sq", name: "Albanian" },
  { code: "sr", name: "Serbian" },
  { code: "su", name: "Sundanese" },
  { code: "sv", name: "Swedish" },
  { code: "sw", name: "Swahili" },
  { code: "ta", name: "Tamil" },
  { code: "te", name: "Telugu" },
  { code: "tg", name: "Tajik" },
  { code: "th", name: "Thai" },
  { code: "tk", name: "Turkmen" },
  { code: "tl", name: "Tagalog" },
  { code: "tr", name: "Turkish" },
  { code: "tt", name: "Tatar" },
  { code: "uk", name: "Ukrainian" },
  { code: "ur", name: "Urdu" },
  { code: "uz", name: "Uzbek" },
  { code: "vi", name: "Vietnamese" },
  { code: "yi", name: "Yiddish" },
  { code: "yo", name: "Yoruba" },
  { code: "zh", name: "Chinese" },
  { code: "yue", name: "Cantonese" },
].sort((a, b) => a.name.localeCompare(b.name));

/** TinyASR regional, script, and dialect codes with readable display labels. */
export const TINYASR_VARIANT_NAMES: Readonly<Record<string, string>> = {
  "ar-DZ": "Arabic (Algerian)",
  "ar-EG": "Arabic (Egyptian)",
  "ar-Gulf": "Arabic (Gulf)",
  "ar-IQ": "Arabic (Iraqi)",
  "ar-Levantine": "Arabic (Levantine)",
  "ar-LY": "Arabic (Libyan)",
  "ar-MA": "Arabic (Moroccan)",
  "ar-MR": "Arabic (Mauritanian)",
  "ar-SD": "Arabic (Sudanese)",
  "ar-TN": "Arabic (Tunisian)",
  "ar-YE": "Arabic (Yemeni)",
  "hi-Deva": "Hindi (Devanagari)",
  "ja-Hira": "Japanese (Hiragana)",
  "ja-Kana": "Japanese (Katakana)",
  "ku-Kurmanji": "Kurdish (Kurmanji)",
  "ku-Sorani": "Kurdish (Sorani)",
  "mr-Deva": "Marathi (Devanagari)",
  "no-Bokmål": "Norwegian (Bokmål)",
  "no-Nynorsk": "Norwegian (Nynorsk)",
  "sr-Latn": "Serbian (Latin)",
  "uz-Cyrl": "Uzbek (Cyrillic)",
  "uz-Latin-Russian": "Uzbek (Latin, Russian)",
  "uz-Latn": "Uzbek (Latin)",
  "zh-Hans": "Chinese (Simplified)",
  "zh-Hant": "Chinese (Traditional)",
};

const EXACT_LANGUAGE_NAMES: ReadonlyMap<string, string> = new Map([
  ...WHISPER_LANGUAGES.map((language) => [language.code.toLowerCase(), language.name] as const),
  ...Object.entries(TINYASR_VARIANT_NAMES).map(
    ([code, name]) => [code.toLowerCase(), name] as const,
  ),
  ["nb", "Norwegian (Bokmål)"],
]);

const SPEECH_CODE_SET = new Set([
  ...WHISPER_LANGUAGES.map((language) => language.code),
  ...Object.keys(TINYASR_VARIANT_NAMES),
]);

/** All speech language codes Ground Control can display in pickers or filters. */
export const SPEECH_LANGUAGE_CODES = [...SPEECH_CODE_SET].sort((a, b) =>
  getLanguageName(a).localeCompare(getLanguageName(b)),
);

/** Look up the display name for a language code. Returns the code itself as fallback. */
export function getLanguageName(code: string): string {
  const normalized = code.replaceAll("_", "-");
  const exact = EXACT_LANGUAGE_NAMES.get(normalized.toLowerCase());
  if (exact) return exact;
  const base = normalized.split("-")[0]?.toLowerCase() ?? normalized.toLowerCase();
  return EXACT_LANGUAGE_NAMES.get(base) ?? code.toUpperCase();
}
