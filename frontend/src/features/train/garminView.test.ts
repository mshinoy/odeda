import { describe, expect, it } from "vitest";
import type { GarminScores } from "@/api/queries/useGarminScores";
import { balanceRows, factors, humanize, raceRows, readings, recovery } from "@/features/train/garminView";

const VIEW = {
  has_data: true,
  first_day: "2026-09-01",
  latest: {
    endurance_score: { value: 4691, day: "2026-12-02" },
    ftp_run_w: { value: 414, day: "2026-12-02" },
    impact_load: { value: 13872, day: "2026-12-02" },
    tolerance_load: { value: 20351, day: "2026-12-02" },
    fitness_age: { value: 34.5, day: "2026-12-02" },
  },
  readiness: {
    day: "2026-12-02",
    readiness_recovery_pct: 69,
    readiness_acwr_pct: 84,
    readiness_sleep_pct: 0,
  },
  load_balance: {
    day: "2026-12-02",
    load_aero_low: 933,
    load_aero_low_min: 193,
    load_aero_low_max: 369,
    load_aero_high: 0,
    load_aero_high_min: 299,
    load_aero_high_max: 475,
    load_anaerobic: 19,
    load_anaerobic_min: 0,
    load_anaerobic_max: 176,
  },
  races: [
    {
      label: "5 k", distance_m: 5000, garmin_s: 1545, garmin_day: "2026-12-02",
      garmin_first_s: 1542, garmin_first_day: "2026-09-01", your_best_s: 2176, your_best_day: "2026-01-02",
    },
    {
      label: "Half marathon", distance_m: 21097.5, garmin_s: 8134, garmin_day: "2026-12-02",
      garmin_first_s: 8061, garmin_first_day: "2026-09-01", your_best_s: null, your_best_day: null,
    },
  ],
  odeda_projection: null,
  odeda_readiness: null,
} as unknown as GarminScores;

describe("garminView", () => {
  it("shows Garmin's predictions against your best and how they moved", () => {
    const rows = raceRows(VIEW, (d) => d);
    expect(rows[0]).toMatchObject({ garmin: "25:45", yourBest: "36:16", moved: null });
    expect(rows[0]?.gap).toBe("Garmin is 10:31 faster than your best");
    expect(rows[1]).toMatchObject({ garmin: "2:15:34", yourBest: null, gap: null });
    expect(rows[1]?.moved).toBe("1:13 slower since 2026-09-01");
  });

  it("puts each load against its target range", () => {
    const [low, high, an] = balanceRows(VIEW.load_balance);
    expect(low?.state).toBe("above");
    expect(high?.state).toBe("below");
    expect(an?.state).toBe("in");
    expect(high?.targetFromPct).toBeLessThan(high?.targetToPct ?? 0);
    expect(balanceRows(null)).toEqual([]);
  });

  it("lists the readings with their days and leaves out what is missing", () => {
    const r = readings(VIEW);
    expect(r.map((x) => x.label)).toEqual([
      "Endurance score", "Running threshold power", "Fitness age", "Running impact this week",
    ]);
    expect(r.find((x) => x.label === "Running impact this week")?.value).toBe("13,872 of 20,351");
  });

  it("names only the readiness factors that weighed in", () => {
    expect(factors(VIEW.readiness)).toEqual([
      { label: "Recovery time", pct: 69 },
      { label: "Acute load", pct: 84 },
    ]);
  });

  it("makes codes and minutes readable", () => {
    expect(humanize("AEROBIC_HIGH_SHORTAGE")).toBe("Aerobic high shortage");
    expect(humanize(null)).toBeNull();
    expect(recovery(1169)).toBe("19 h 29 min");
    expect(recovery(45)).toBe("45 min");
    expect(recovery(null)).toBeNull();
  });
});

import { batteryLines, sleepNeed } from "@/features/train/garminView";

describe("sleep and battery", () => {
  const sleep = {
    night_day: "2026-12-02", need_min: 470, baseline_min: 470, feedback: "NO_CHANGE_NO_ADJUSTMENTS",
    bedtime_from_min: 1250, bedtime_to_min: 1270, window_status: "ONBOARDING", slept_min: 408,
  };
  it("sets the need against last night", () => {
    expect(sleepNeed(sleep)).toEqual({
      need: "7 h 50 min",
      lastNight: "6 h 48 min last night, 1 h 02 min short",
      bedtime: "20:50 to 21:10",
      why: null,
      learning: true,
    });
  });
  it("says so when last night met it, and names a reason when the need moved", () => {
    expect(sleepNeed({ ...sleep, slept_min: 465 })?.lastNight).toBe("7 h 45 min last night, about what it asks");
    expect(sleepNeed({ ...sleep, feedback: "INCREASED_TRAINING", slept_min: null })).toMatchObject({
      why: "Increased training",
      lastNight: null,
    });
    expect(sleepNeed(null)).toBeNull();
  });
  it("lists battery events with their cost", () => {
    const lines = batteryLines({
      verdict: null,
      events: [{ day: "2026-12-02", activity_id: "1", activity_name: "Doha Running", impact: -8, duration_s: 3240, feedback: "IMPROVING_AEROBIC_BASE" }],
    });
    expect(lines).toEqual([{ title: "Doha Running", impact: "−8", feedback: "Improving aerobic base", day: "2026-12-02" }]);
    expect(batteryLines(null)).toEqual([]);
  });
});
