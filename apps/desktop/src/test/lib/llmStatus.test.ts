import { describe, expect, it } from "vitest";

import { llmStatusRefetchInterval } from "@/lib/llmStatus";
import type { LLMProviderStatusResponse } from "@/types/api";

const STATUS: LLMProviderStatusResponse = {
  provider_id: "opencode_go",
  display_name: "OpenCode Go",
  is_local: false,
  model_id: "deepseek-v4.1-flash",
  model_name: "deepseek-v4.1-flash",
  is_available: true,
  llm_enabled: true,
};

describe("llmStatusRefetchInterval", () => {
  it("polls quickly while an enabled provider is initialising", () => {
    expect(llmStatusRefetchInterval({ ...STATUS, is_available: false })).toBe(1_500);
  });

  it("backs off once the provider is available", () => {
    expect(llmStatusRefetchInterval(STATUS)).toBe(15_000);
    expect(llmStatusRefetchInterval(STATUS, false)).toBe(false);
  });

  it("stops polling when the provider is disabled or unknown", () => {
    expect(llmStatusRefetchInterval({ ...STATUS, llm_enabled: false })).toBe(false);
    expect(llmStatusRefetchInterval(undefined)).toBe(false);
  });
});
