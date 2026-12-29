/**
 * Unit tests for the pure Voice Agent formatting helpers.
 */

import { describe, expect, it } from "vitest";

import { formatKeycap, splitHotkey, toPlainSpeechText } from "@/components/voice-agent/agentFormat";

describe("toPlainSpeechText", () => {
  it("returns an empty string for empty or whitespace input", () => {
    expect(toPlainSpeechText("")).toBe("");
    expect(toPlainSpeechText("  \n \n ")).toBe("");
  });

  it("leaves plain prose untouched", () => {
    expect(toPlainSpeechText("Paris is the capital of France.")).toBe(
      "Paris is the capital of France.",
    );
  });

  it("strips bold and italic emphasis", () => {
    expect(toPlainSpeechText("**Use a Naming Convention** and *stay* __very__ _consistent_.")).toBe(
      "Use a Naming Convention and stay very consistent.",
    );
    expect(toPlainSpeechText("***really*** important")).toBe("really important");
  });

  it("keeps underscores inside identifiers and lone asterisks in maths", () => {
    expect(toPlainSpeechText("Call snake_case_name when 2 * 3 = 6")).toBe(
      "Call snake_case_name when 2 * 3 = 6",
    );
  });

  it("strips heading markers", () => {
    expect(toPlainSpeechText("# Title\n## Sub heading ##\nBody")).toBe("Title\nSub heading\nBody");
  });

  it("keeps list items on their own lines without markers", () => {
    const md = "Tips:\n- **First**: do this\n* second\n+ third\n1. one\n2) two";
    expect(toPlainSpeechText(md)).toBe(
      "Tips:\nFirst: do this\nsecond\nthird\none\ntwo",
    );
  });

  it("handles the raw markdown the backend actually sends", () => {
    const md = "1. **Use a Naming Convention**: Pick one style.\n2. **Be Consistent**: Stick to it.";
    expect(toPlainSpeechText(md)).toBe(
      "Use a Naming Convention: Pick one style.\nBe Consistent: Stick to it.",
    );
  });

  it("strips task-list boxes and blockquote markers", () => {
    expect(toPlainSpeechText("- [x] done\n- [ ] todo\n> quoted\n>> nested")).toBe(
      "done\ntodo\nquoted\nnested",
    );
  });

  it("removes inline code backticks but keeps the code text", () => {
    expect(toPlainSpeechText("Run `pnpm test` now, or ``npm run x``.")).toBe(
      "Run pnpm test now, or npm run x.",
    );
  });

  it("replaces fenced code blocks with a marker", () => {
    const md = "Try this:\n```ts\nconst a = 1;\nconsole.log(a);\n```\nThat prints one.";
    expect(toPlainSpeechText(md)).toBe("Try this:\n(code)\nThat prints one.");
  });

  it("hides an unfinished code fence while streaming", () => {
    expect(toPlainSpeechText("Try this:\n```ts\nconst a")).toBe("Try this:\n(code)");
    expect(toPlainSpeechText("Try this:\n``")).toBe("Try this:");
  });

  it("keeps link labels and drops the destination", () => {
    expect(toPlainSpeechText("See [the **docs**](https://example.com/a/b) for more.")).toBe(
      "See the docs for more.",
    );
    expect(toPlainSpeechText("![diagram](https://example.com/a.png)")).toBe("diagram");
  });

  it("does not leak brackets from an unfinished link", () => {
    expect(toPlainSpeechText("See [the docs](https://exam")).toBe("See the docs");
    expect(toPlainSpeechText("See [the docs](")).toBe("See the docs");
    expect(toPlainSpeechText("See [the docs]")).toBe("See the docs");
    expect(toPlainSpeechText("See [the do")).toBe("See the do");
  });

  it("shortens bare URLs to their host", () => {
    expect(toPlainSpeechText("Visit https://www.example.com/path/to/page?x=1 today")).toBe(
      "Visit example.com/… today",
    );
    expect(toPlainSpeechText("Visit https://example.com/.")).toBe("Visit example.com.");
    expect(toPlainSpeechText("<https://example.com/a>")).toBe("example.com/…");
    expect(toPlainSpeechText("go to (https://example.com)")).toBe("go to (example.com)");
  });

  it("shortens URLs used as link labels and survives a half-typed scheme", () => {
    expect(toPlainSpeechText("[https://example.com/long/url](https://example.com/long/url)")).toBe(
      "example.com/…",
    );
    expect(toPlainSpeechText("See https://")).toBe("See");
    expect(toPlainSpeechText("See https://exa")).toBe("See exa");
  });

  it("does not leak asterisks from unclosed emphasis while streaming", () => {
    expect(toPlainSpeechText("**Use a Nam")).toBe("Use a Nam");
    expect(toPlainSpeechText("Use **a Naming** Conv**")).toBe("Use a Naming Conv");
    expect(toPlainSpeechText("1. **Use a Naming Convention**: Be con")).toBe(
      "Use a Naming Convention: Be con",
    );
    expect(toPlainSpeechText("text *")).toBe("text *");
    expect(toPlainSpeechText("text **")).toBe("text");
    expect(toPlainSpeechText("- ")).toBe("");
    expect(toPlainSpeechText("##")).toBe("");
  });

  it("is stable on every prefix of a streamed answer (no markup characters leak)", () => {
    const full =
      "## Tips\n1. **Use a Naming Convention**: see [the guide](https://example.com/guide).\n2. *Be* `consistent`.\n```py\nx = 1\n```\nDone.";
    for (let i = 0; i <= full.length; i += 1) {
      const out = toPlainSpeechText(full.slice(0, i));
      expect(out).not.toMatch(/\*\*|__|`|\]\(|^#/m);
      expect(out).not.toMatch(/[[\]]/);
    }
    expect(toPlainSpeechText(full)).toBe(
      "Tips\nUse a Naming Convention: see the guide.\nBe consistent.\n(code)\nDone.",
    );
  });

  it("drops horizontal rules and table scaffolding", () => {
    expect(toPlainSpeechText("a\n---\nb")).toBe("a\n\nb");
    expect(toPlainSpeechText("| Name | Age |\n|------|-----|\n| Ann | 3 |")).toBe(
      "Name, Age\n\nAnn, 3",
    );
  });

  it("removes inline html tags and strikethrough", () => {
    expect(toPlainSpeechText("a <b>bold</b> and ~~gone~~ word")).toBe("a bold and gone word");
  });

  it("treats escaped markdown characters as literal", () => {
    expect(toPlainSpeechText("price is 5\\*3 and \\_x\\_")).toBe("price is 5*3 and _x_");
  });

  it("collapses whitespace and limits blank lines", () => {
    expect(toPlainSpeechText("a   b\t c\r\n\r\n\r\n\r\nd")).toBe("a b c\n\nd");
  });
});

describe("formatKeycap", () => {
  it("upper-cases the first letter only", () => {
    expect(formatKeycap("ctrl")).toBe("Ctrl");
    expect(formatKeycap("v")).toBe("V");
    expect(formatKeycap("F9")).toBe("F9");
    expect(formatKeycap("")).toBe("");
  });
});

describe("splitHotkey", () => {
  it("splits on plus signs and trims", () => {
    expect(splitHotkey("Ctrl+Alt + V")).toEqual(["Ctrl", "Alt", "V"]);
  });

  it("returns a single key unchanged and an empty list for blank input", () => {
    expect(splitHotkey("F9")).toEqual(["F9"]);
    expect(splitHotkey("")).toEqual([]);
  });
});
