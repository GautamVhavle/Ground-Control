import { describe, expect, it } from "vitest";

import { SPEECH_LANGUAGE_CODES, getLanguageName } from "@/lib/languages";

describe("speech language labels", () => {
  it("formats TinyASR script, dialect and regional variants", () => {
    expect(getLanguageName("sr-Latn")).toBe("Serbian (Latin)");
    expect(getLanguageName("zh-Hans")).toBe("Chinese (Simplified)");
    expect(getLanguageName("no-Bokmål")).toBe("Norwegian (Bokmål)");
    expect(getLanguageName("ja-Hira")).toBe("Japanese (Hiragana)");
    expect(getLanguageName("ku-Sorani")).toBe("Kurdish (Sorani)");
    expect(getLanguageName("ar-EG")).toBe("Arabic (Egyptian)");
    expect(getLanguageName("uz-Latin-Russian")).toBe("Uzbek (Latin, Russian)");
  });

  it("falls back to the base language and exposes every picker code", () => {
    expect(getLanguageName("en-US")).toBe("English");
    expect(getLanguageName("unknown-code")).toBe("UNKNOWN-CODE");
    expect(SPEECH_LANGUAGE_CODES).toContain("en");
    expect(SPEECH_LANGUAGE_CODES).toContain("zh-Hans");
    expect(SPEECH_LANGUAGE_CODES).toContain("ar-Gulf");
  });
});
