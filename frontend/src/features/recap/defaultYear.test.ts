import { describe, expect, it } from "vitest";
import { defaultYear, seasonYear } from "@/features/recap/recapModel";

describe("the year a recap opens on", () => {
  it("is last year's all through January, while the files hold it", () => {
    const january = new Date(2027, 0, 31);
    expect(defaultYear([2027, 2026], january)).toBe(2026);
    expect(defaultYear([2027], january)).toBe(2027);
    expect(seasonYear(january)).toBe(2026);
  });

  it("is the newest from February", () => {
    expect(defaultYear([2027, 2026], new Date(2027, 1, 1))).toBe(2027);
    expect(defaultYear([], new Date(2027, 1, 1))).toBeUndefined();
    expect(seasonYear(new Date(2026, 11, 31))).toBe(2026);
  });
});
