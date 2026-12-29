/**
 * Unit tests for the app QueryClient defaults.
 */

import { describe, expect, it } from "vitest";
import { createQueryClient } from "@/lib/queryClient";

describe("createQueryClient", () => {
  it("applies the app cache defaults", () => {
    const queries = createQueryClient().getDefaultOptions().queries;
    expect(queries?.staleTime).toBe(30_000);
    expect(queries?.gcTime).toBe(300_000);
    expect(queries?.refetchOnWindowFocus).toBe(false);
    expect(queries?.refetchInterval).toBeUndefined();
  });
});
