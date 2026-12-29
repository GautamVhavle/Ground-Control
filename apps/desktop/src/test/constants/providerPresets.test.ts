import { describe, expect, it } from "vitest";

import {
  DEFAULT_PROVIDER_PRESET,
  PROVIDER_PRESETS,
  providerPresetFor,
} from "@/constants/providerPresets";

describe("provider presets", () => {
  it("includes OpenCode Go with the official inference endpoint", () => {
    const opencode = PROVIDER_PRESETS.find((preset) => preset.backendProvider === "opencode_go");
    expect(opencode?.key).toBe("opencode-go");
    expect(opencode?.baseUrl).toBe("https://opencode.ai/inference/go/openai/v1");
    expect(opencode?.logo).toBe("/providers/opencode.svg");
    expect(opencode?.apiKeyUrl).toContain("opencode.ai/console/go");
  });

  it("ships official logos for every hosted preset", () => {
    const hosted = PROVIDER_PRESETS.filter(
      (preset) => !preset.local && preset.backendProvider !== "llama_cpp",
    );
    expect(hosted.every((preset) => preset.logo?.startsWith("/providers/"))).toBe(true);
  });

  it("maps persisted provider settings back to the matching card", () => {
    expect(providerPresetFor(null, "anthropic", null).key).toBe("anthropic");
    expect(providerPresetFor(null, "opencode_go", null).key).toBe("opencode-go");
    expect(providerPresetFor(null, "openai_compatible", "https://api.groq.com/openai/v1").key).toBe("groq");
    expect(providerPresetFor(null, "openai_compatible", null).key).toBe("openai");
    expect(providerPresetFor(null, "llama_cpp", null).key).toBe("llama-cpp");
    expect(DEFAULT_PROVIDER_PRESET.backendProvider).toBe("opencode_go");
  });
});
