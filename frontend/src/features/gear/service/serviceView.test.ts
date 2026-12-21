import { describe, expect, it } from "vitest";
import {
  daysOfField,
  dueSummary,
  intervalText,
  leftText,
  metresOfField,
  statusLabel,
  statusTone,
} from "@/features/gear/service/serviceView";

describe("service view", () => {
  it("never shows a status colour without its word", () => {
    for (const status of ["ok", "soon", "overdue"] as const) {
      expect(statusLabel[status]).toBeTruthy();
    }
    expect(statusTone.overdue).toBe("critical");
    expect(statusTone.soon).toBe("warning");
  });

  it("words the distance and days left, and over", () => {
    const base = { status: "ok", interval_m: 600000, interval_days: 90 } as const;
    expect(leftText({ ...base, km_left: 412, days_left: 3 })).toBe("412 km left · 3 days left");
    expect(leftText({ ...base, km_left: -50, days_left: -1 })).toBe("50.0 km over · 1 day over");
    expect(leftText({ ...base, km_left: null, days_left: 20 })).toBe("20 days left");
  });

  it("states the rule", () => {
    expect(intervalText({ interval_m: 600000, interval_days: 90 })).toBe("every 600 km or 90 days");
    expect(intervalText({ interval_m: null, interval_days: 365 })).toBe("every 365 days");
  });

  it("reads form boxes: blank or bad is null", () => {
    expect(metresOfField("600")).toBe(600000);
    expect(metresOfField("")).toBeNull();
    expect(metresOfField("-4")).toBeNull();
    expect(metresOfField("abc")).toBeNull();
    expect(daysOfField("90")).toBe(90);
    expect(daysOfField("1.5")).toBeNull();
    expect(daysOfField("")).toBeNull();
  });

  it("summarises the counts", () => {
    expect(dueSummary(2, 1)).toBe("2 overdue, 1 due soon");
    expect(dueSummary(0, 3)).toBe("3 due soon");
    expect(dueSummary(0, 0)).toBe("");
  });
});
