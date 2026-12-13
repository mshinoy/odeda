import { describe, expect, it } from "vitest";
import type { WeeklyKmWeek } from "@/charts/plan/buildWeeklyKmOption";
import {
  addWeeks,
  mondayOf,
  moveWindow,
  weeksBetween,
  windowBounds,
  windowControls,
  windowWeeks,
  WINDOW_LENGTH,
  WINDOW_STEP,
} from "@/features/today/weeklyKmWindow";

const THIS = "2026-12-07";
const wk = (start: string, km: number, plannedKm: number | null = null): WeeklyKmWeek => ({
  start,
  km,
  plannedKm,
});
/** Runs from 2026-08-31 and a plan to the week of 2027-01-18, as on the real data. */
const series = [
  wk("2026-08-31", 5),
  wk("2026-09-07", 9, 9),
  wk("2026-12-07", 36.5, 20),
  wk("2027-01-18", 0, 9),
];

describe("week arithmetic", () => {
  it("finds the Monday of any day, Sunday included", () => {
    expect(mondayOf("2026-12-07")).toBe("2026-12-07");
    expect(mondayOf("2026-12-13")).toBe("2026-12-07");
    expect(mondayOf("2026-12-14")).toBe("2026-12-14");
    expect(mondayOf("2027-01-15")).toBe("2027-01-11");
  });
  it("counts the New Year week once", () => {
    expect(mondayOf("2027-01-01")).toBe("2026-12-28");
    expect(mondayOf("2027-01-03")).toBe("2026-12-28");
    expect(mondayOf("2027-01-04")).toBe("2027-01-04");
    expect(addWeeks("2026-12-21", 2)).toBe("2027-01-04");
    expect(weeksBetween("2026-12-21", "2027-01-11")).toBe(3);
    expect(weeksBetween("2027-01-11", "2026-12-21")).toBe(-3);
  });
});

describe("windowWeeks", () => {
  it("opens on six weeks behind this one and two ahead", () => {
    const weeks = windowWeeks(series, THIS, 0);
    expect(weeks).toHaveLength(WINDOW_LENGTH);
    expect(weeks[0]?.start).toBe("2026-10-26");
    expect(weeks[8]?.start).toBe("2026-12-21");
  });
  it("fills a week with no run as zero and a week without a plan as no line", () => {
    const weeks = windowWeeks(series, THIS, 0);
    expect(weeks[0]).toEqual({ start: "2026-10-26", km: 0, plannedKm: null });
    expect(weeks[6]).toEqual(wk("2026-12-07", 36.5, 20));
  });
  it("moves by whole weeks and keeps its length", () => {
    expect(windowWeeks(series, THIS, -4)[0]?.start).toBe("2026-09-28");
    expect(windowWeeks(series, THIS, 4)[8]?.start).toBe("2027-01-18");
    expect(windowWeeks(series, THIS, 4)[8]?.plannedKm).toBe(9);
  });
  it("shows an empty axis where there is nothing", () => {
    const weeks = windowWeeks([], THIS, 4);
    expect(weeks).toHaveLength(WINDOW_LENGTH);
    expect(weeks.every((w) => w.km === 0 && w.plannedKm === null)).toBe(true);
  });
});

describe("windowBounds", () => {
  it("stops earlier at the first week with data", () => {
    // Opens at 2026-10-26; the first data is 2026-08-31, nine weeks before.
    expect(windowBounds(series, THIS, "2027-01-15").min).toBe(-8);
    expect(windowWeeks(series, THIS, -8)[0]?.start).toBe("2026-08-31");
  });
  it("stops later at the race week plus two", () => {
    // Closes at 2026-12-21; the race week is 2027-01-11, so the limit is 2027-01-25.
    expect(windowBounds(series, THIS, "2027-01-15").max).toBe(5);
  });
  it("falls back to the last week there is when no race is named", () => {
    expect(windowBounds(series, THIS, null).max).toBe(4);
  });
  it("has nowhere to go when the history is shorter than the window", () => {
    expect(windowBounds([wk("2026-12-07", 5)], THIS, null)).toEqual({ min: 0, max: 0 });
    expect(windowBounds([], THIS, null)).toEqual({ min: 0, max: 0 });
  });
  it("never lets a race already behind the window pull the bound below zero", () => {
    expect(windowBounds(series, THIS, "2026-11-01").max).toBe(0);
  });
});

describe("moveWindow and the controls", () => {
  const bounds = { min: -8, max: 5 };
  it("moves four weeks at a time, so views overlap", () => {
    expect(WINDOW_STEP).toBeLessThan(WINDOW_LENGTH);
    expect(moveWindow(0, -WINDOW_STEP, bounds)).toBe(-4);
    expect(moveWindow(-4, WINDOW_STEP, bounds)).toBe(0);
  });
  it("is held at either end", () => {
    expect(moveWindow(-6, -WINDOW_STEP, bounds)).toBe(-8);
    expect(moveWindow(3, WINDOW_STEP, bounds)).toBe(5);
  });
  it("shows both arrows and no way back where the window opens", () => {
    expect(windowControls(0, bounds)).toEqual({
      canGoEarlier: true,
      canGoLater: true,
      showBack: false,
    });
  });
  it("disables an arrow at its end and offers the way back once moved", () => {
    expect(windowControls(-8, bounds)).toEqual({
      canGoEarlier: false,
      canGoLater: true,
      showBack: true,
    });
    expect(windowControls(5, bounds)).toEqual({
      canGoEarlier: true,
      canGoLater: false,
      showBack: true,
    });
  });
  it("disables both arrows when there is nothing to scroll", () => {
    expect(windowControls(0, { min: 0, max: 0 })).toEqual({
      canGoEarlier: false,
      canGoLater: false,
      showBack: false,
    });
  });
});
