import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { setUnitSystem } from "@/lib/format";
import { parseDistance, weekDays } from "@/features/plan/planEdit";

describe("parseDistance", () => {
  it("reads kilometres as metres, with a comma or a point", () => {
    expect(parseDistance("6.5")).toEqual({ metres: 6500 });
    expect(parseDistance("6,5")).toEqual({ metres: 6500 });
    expect(parseDistance(" 12 ")).toEqual({ metres: 12000 });
  });

  it("treats empty as leaving the distance alone", () => {
    expect(parseDistance("")).toEqual({ metres: null });
    expect(parseDistance("  ")).toEqual({ metres: null });
  });

  it("refuses what is not a sensible distance", () => {
    expect(parseDistance("abc")).toHaveProperty("error");
    expect(parseDistance("0")).toHaveProperty("error");
    expect(parseDistance("-3")).toHaveProperty("error");
    expect(parseDistance("900")).toHaveProperty("error");
  });
});

describe("weekDays", () => {
  it("is the seven days from the Monday", () => {
    const days = weekDays("2026-11-09");
    expect(days).toHaveLength(7);
    expect(days[0]).toBe("2026-11-09");
    expect(days[6]).toBe("2026-11-15");
  });

  it("crosses a month end", () => {
    expect(weekDays("2026-11-30")[1]).toBe("2026-12-01");
  });
});

describe("parseDistance on imperial", () => {
  beforeEach(() => setUnitSystem("imperial"));
  afterEach(() => setUnitSystem("metric"));

  it("reads what is typed as miles", () => {
    // 6.5 mi * 1609.344 = 10460.736 m
    expect(parseDistance("6.5")).toEqual({ metres: 10461 });
    expect(parseDistance("13.1")).toEqual({ metres: 21082 });
  });

  it("names miles in the refusal", () => {
    expect(parseDistance("abc")).toEqual({ error: "A distance in miles, such as 6.5." });
  });
});
