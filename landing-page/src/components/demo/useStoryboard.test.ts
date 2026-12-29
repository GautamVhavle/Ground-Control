import { describe, expect, it } from "vitest";

import { nextStepIndex, totalDuration } from "./useStoryboard";

describe("nextStepIndex", () => {
  it("advances by one", () => {
    expect(nextStepIndex(0, 3)).toBe(1);
  });

  it("wraps to the start when looping", () => {
    expect(nextStepIndex(2, 3)).toBe(0);
  });

  it("stays on the last step when not looping", () => {
    expect(nextStepIndex(2, 3, false)).toBe(2);
  });
});

describe("totalDuration", () => {
  it("sums step durations", () => {
    expect(totalDuration([{ duration: 1000 }, { duration: 2500 }])).toBe(3500);
  });
});
