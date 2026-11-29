import { describe, expect, it } from "vitest";
import { addDays, recoveryWithDates } from "@/features/race/reviewView";

describe("addDays", () => {
  it("crosses a month and a year", () => {
    expect(addDays("2027-01-15", 1)).toBe("2027-01-16");
    expect(addDays("2027-01-30", 3)).toBe("2027-02-02");
    expect(addDays("2026-12-30", 3)).toBe("2027-01-02");
  });
});

describe("recoveryWithDates", () => {
  it("dates each day from the race", () => {
    const days = recoveryWithDates("2027-01-15", [
      { offset: 1, kind: "rest", km: null, title: "Rest" },
      { offset: 3, kind: "easy", km: 4, title: "Easy" },
    ]);
    expect(days.map((d) => d.day)).toEqual(["2027-01-16", "2027-01-18"]);
  });
});
