import { describe, expect, it } from "vitest";
import {
  activePreset,
  customStart,
  isoDay,
  presetRange,
  rangeLabel,
} from "@/features/activities/datePresets";

const TODAY = new Date(2026, 10, 29); // 29 Nov 2026, local

describe("presetRange", () => {
  it("is open on both ends for all time", () => {
    expect(presetRange("all", TODAY)).toEqual({ start: null, end: null });
  });

  it("holds 30 calendar days, today included", () => {
    // 29 Nov back 29 days is 31 Oct.
    expect(presetRange("30d", TODAY)).toEqual({ start: "2026-10-31", end: "2026-11-29" });
  });

  it("holds 90 calendar days across a year boundary", () => {
    // 15 Jan 2027 back 89 days is 18 Oct 2026.
    expect(presetRange("90d", new Date(2027, 0, 15))).toEqual({
      start: "2026-10-18",
      end: "2027-01-15",
    });
  });

  it("runs from 1 Jan to today for this year, and the whole of last year", () => {
    expect(presetRange("year", TODAY)).toEqual({ start: "2026-01-01", end: "2026-11-29" });
    expect(presetRange("last-year", TODAY)).toEqual({ start: "2025-01-01", end: "2025-12-31" });
  });
});

describe("activePreset", () => {
  it("keeps All time and 30 days apart when the page opens on 30 days", () => {
    // The Activities page once passed its 30-day default as "all time", so the chip showed 11 rows.
    const thirty = presetRange("30d", TODAY);
    expect(activePreset(thirty, TODAY)).toBe("30d");
    expect(activePreset({ start: null, end: null }, TODAY)).toBe("all");
  });

  it("lights the preset whose range it is", () => {
    expect(activePreset({ start: null, end: null }, TODAY)).toBe("all");
    expect(activePreset(presetRange("90d", TODAY), TODAY)).toBe("90d");
    expect(activePreset(presetRange("last-year", TODAY), TODAY)).toBe("last-year");
  });

  it("lights All time for the stored range when a page defaults to it", () => {
    const stored = { start: "2022-11-23", end: "2026-11-29" };
    expect(activePreset(stored, TODAY, stored)).toBe("all");
    expect(activePreset(stored, TODAY)).toBe("custom");
  });

  it("is custom for any other range, including one open bound", () => {
    expect(activePreset({ start: "2026-03-01", end: "2026-03-31" }, TODAY)).toBe("custom");
    expect(activePreset({ start: "2026-03-01", end: null }, TODAY)).toBe("custom");
  });

  it("is custom once the day moves on from a saved 30-day link", () => {
    expect(activePreset(presetRange("30d", TODAY), new Date(2026, 11, 2))).toBe("custom");
  });
});

describe("customStart and isoDay", () => {
  it("opens a custom range on the last 30 days, never empty", () => {
    const r = customStart(TODAY);
    expect(r.start).toBe("2026-10-31");
    expect(r.end).toBe("2026-11-29");
  });

  it("formats the local day, not the UTC one", () => {
    expect(isoDay(new Date(2026, 0, 1, 0, 30))).toBe("2026-01-01");
  });
});

describe("rangeLabel", () => {
  it("names a preset and spells out any other range", () => {
    expect(rangeLabel(presetRange("90d", TODAY), TODAY)).toBe("90 days");
    expect(rangeLabel({ start: null, end: null }, TODAY)).toBe("All time");
    expect(rangeLabel({ start: "2026-03-01", end: "2026-03-31" }, TODAY)).toBe(
      "1 Mar 26 – 31 Mar 26",
    );
    expect(rangeLabel({ start: "2026-03-01", end: null }, TODAY)).toBe("From 1 Mar 26");
  });
});
