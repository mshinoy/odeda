import { describe, expect, it } from "vitest";
import type { RecapActivity } from "@/api/adapters";
import { warpCamera } from "@/features/recap/drawRecap";
import { buildRecap, DURATION_S, toShape, totalsAt } from "@/features/recap/recapModel";

// Google's example line: (38.5,-120.2) (40.7,-120.95) (43.252,-126.453).
const LINE = "_p~iF~ps|U_ulLnnqC_mqNvxq`@";

const activity = (over: Partial<RecapActivity>): RecapActivity => ({
  day: "2026-03-05",
  type: "running",
  distanceM: 5000,
  movingS: 1800,
  elevationGainM: 20,
  shape: LINE,
  ...over,
});

describe("toShape", () => {
  it("centres a route on its bounding box, north up", () => {
    const shape = toShape(LINE);
    const [start, , end] = shape?.pieces[0] ?? [];
    // The start is the south-east end: right of and below the middle.
    expect(start?.[0]).toBeCloseTo((shape?.width ?? 0) / 2);
    expect(start?.[1]).toBeCloseTo((shape?.height ?? 0) / 2);
    expect(end?.[1]).toBeCloseTo(-(shape?.height ?? 0) / 2);
  });

  it("is nothing without GPS", () => expect(toShape("")).toBeNull());
});

describe("buildRecap", () => {
  const model = buildRecap(2026, [
    activity({}),
    activity({ type: "strength_training", distanceM: 0, shape: "" }),
    activity({ day: "2026-09-01", type: "cycling", distanceM: 30_000 }),
    activity({ day: "2026-09-02", type: "treadmill_running", shape: "" }),
    activity({ day: "2026-12-20", type: "hiking", distanceM: 3000 }),
  ]);

  it("counts runs, rides and walks, with or without a route", () => {
    expect(model.items.map((i) => i.kind)).toEqual(["run", "ride", "run", "walk"]);
    expect(model.drawn).toHaveLength(3);
  });

  it("starts from nothing and ends on the year's totals", () => {
    expect(totalsAt(model, 0).count).toBe(0);
    const end = totalsAt(model, DURATION_S);
    expect(end.count).toBe(4);
    expect(end.distanceM).toBeCloseTo(43_000);
    expect(end.byKind).toEqual({ run: 10_000, ride: 30_000, walk: 3000 });
  });

  it("names the highlights", () => {
    expect(model.highlights).toEqual({ longestRunM: 5000, longestRideM: 30_000, topMonth: 8 });
    expect(model.lastMonth).toBe(11);
  });

  it("flies the warp forward, then pulls back to show the last few", () => {
    expect(warpCamera(model, 0)).toBeLessThanOrEqual(0);
    expect(warpCamera(model, model.drawn[2]?.startS ?? 0)).toBeCloseTo(2);
    expect(warpCamera(model, DURATION_S)).toBeCloseTo(0);
  });

  it("copes with a year of nothing", () => {
    const empty = buildRecap(2026, []);
    expect(empty.drawn).toEqual([]);
    expect(warpCamera(empty, 5)).toBe(0);
  });
});
