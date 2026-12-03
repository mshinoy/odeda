import { describe, expect, it } from "vitest";
import { shortWatch } from "@/features/health/watchName";

describe("shortWatch", () => {
  it("keeps the model and drops the size and screen", () => {
    expect(shortWatch("fenix 8 - 43mm, AMOLED")).toBe("Fenix 8");
    expect(shortWatch("Forerunner 245")).toBe("Forerunner 245");
  });
  it("has nothing for an unnamed watch", () => {
    expect(shortWatch(null)).toBeNull();
    expect(shortWatch("")).toBeNull();
  });
});
