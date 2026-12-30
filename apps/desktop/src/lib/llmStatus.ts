import type { LLMProviderStatusResponse } from "@/types/api";

/** Poll quickly while an enabled provider is initialising, then back off to a health check. */
export function llmStatusRefetchInterval(
  status: LLMProviderStatusResponse | undefined,
  healthyMs: number | false = 15_000,
): number | false {
  if (!status?.llm_enabled) return false;
  return status.is_available ? healthyMs : 1_500;
}
