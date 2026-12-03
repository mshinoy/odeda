import { describe, expect, it } from "vitest";
import type { RunningForm } from "@/api/adapters";
import {
  economyLine,
  fadeLines,
  formTiles,
  hasForm,
  powerZoneShares,
  teLabelText,
} from "@/features/activity/runningForm";

const NONE: RunningForm = {
  avgPowerW: null, normPowerW: null, maxPowerW: null, gctMs: null, vertOscCm: null,
  vertRatio: null, strideCm: null, gapMps: null, trainingLoad: null, teLabel: null,
  bbChange: null, powerZoneS: null, staminaStartPct: null, staminaEndPct: null, staminaMinPct: null,
};
const FENIX: RunningForm = {
  ...NONE, avgPowerW: 248, normPowerW: 273, maxPowerW: 420, gctMs: 274.8, vertOscCm: 6.89,
  vertRatio: 8.47, strideCm: 81.85, trainingLoad: 53.96, teLabel: "AEROBIC_BASE", bbChange: -8,
  powerZoneS: [1398.1, 11, 0, 0, 0], staminaStartPct: 100, staminaEndPct: 82, staminaMinPct: 82,
};

describe("formTiles", () => {
  it("shows every measure the watch recorded", () => {
    const tiles = Object.fromEntries(formTiles(FENIX).map((t) => [t.key, t]));
    expect(tiles.power).toMatchObject({ value: "248 W", note: "normalized 273 · peak 420" });
    expect(tiles.gct?.value).toBe("275 ms");
    expect(tiles.bounce).toMatchObject({ value: "6.9 cm", note: "8.5 % of your stride" });
    expect(tiles.stride?.value).toBe("0.82 m");
    expect(tiles.stamina).toMatchObject({ value: "100 → 82 %", note: null });
    expect(tiles.load).toMatchObject({ value: "54", note: "Aerobic base" });
    expect(tiles.battery).toMatchObject({ value: "−8", note: "spent on this run" });
  });

  it("leaves out what was not recorded rather than showing zeros", () => {
    expect(formTiles(NONE)).toEqual([]);
    expect(formTiles({ ...NONE, strideCm: 90 }).map((t) => t.key)).toEqual(["stride"]);
  });

  it("notes a stamina low point only when it is below where the run ended", () => {
    const t = formTiles({ ...FENIX, staminaMinPct: 70 }).find((x) => x.key === "stamina");
    expect(t?.note).toBe("low point 70 %");
  });
});

describe("powerZoneShares", () => {
  it("turns seconds into shares that sum to 100", () => {
    const shares = powerZoneShares(FENIX.powerZoneS) ?? [];
    expect(shares).toHaveLength(5);
    expect(shares.reduce((a, s) => a + s.pct, 0)).toBeCloseTo(100);
    expect(shares[0]?.label).toBe("23:18");
  });

  it("is null when not recorded or empty", () => {
    expect(powerZoneShares(null)).toBeNull();
    expect(powerZoneShares([0, 0, 0, 0, 0])).toBeNull();
  });
});

describe("hasForm and labels", () => {
  it("has no panel for a run with nothing recorded", () => {
    expect(hasForm(null)).toBe(false);
    expect(hasForm(NONE)).toBe(false);
    expect(hasForm(FENIX)).toBe(true);
  });
  it("makes a label readable", () => {
    expect(teLabelText("AEROBIC_BASE")).toBe("Aerobic base");
    expect(teLabelText(null)).toBeNull();
  });
});

describe("fadeLines", () => {
  const fade = [
    { measure: "gct_ms", label: "Ground contact", unit: "ms", firstHalf: 270, secondHalf: 281, changePct: 4.1 },
    { measure: "stride_cm", label: "Stride", unit: "cm", firstHalf: 82, secondHalf: 79.5, changePct: -3 },
    { measure: "power_w", label: "Power", unit: "W", firstHalf: 250, secondHalf: 251, changePct: 0.4 },
    { measure: "vert_osc_cm", label: "Bounce", unit: "cm", firstHalf: 7.1, secondHalf: 6.8, changePct: -4.2 },
  ];
  it("says which way each measure moved and whether that is the costly way", () => {
    const lines = Object.fromEntries(fadeLines(fade).map((l) => [l.key, l]));
    expect(lines.gct_ms).toMatchObject({ value: "270 → 281 ms", change: "+4 %", tone: "worse" });
    expect(lines.stride_cm).toMatchObject({ value: "82.0 → 79.5 cm", change: "−3 %", tone: "worse" });
    expect(lines.power_w).toMatchObject({ change: "steady", tone: "steady" });
    expect(lines.vert_osc_cm?.tone).toBe("better");
  });
  it("is empty without data", () => {
    expect(fadeLines(null)).toEqual([]);
  });
});

describe("economyLine", () => {
  it("compares with the usual once there is one", () => {
    expect(economyLine({ ...FENIX, workKjPerKm: 3.9, workVsTypicalPct: -5, workPeers: 6 })).toBe(
      "3.9 kJ per km, 5 % less than your usual over 6 runs",
    );
    expect(economyLine({ ...FENIX, workKjPerKm: 3.9, workVsTypicalPct: 0.4, workPeers: 6 })).toContain("the same as");
  });
  it("says there is nothing to compare with yet", () => {
    expect(economyLine({ ...FENIX, workKjPerKm: 4.1, workVsTypicalPct: null })).toContain("nothing to compare");
    expect(economyLine(FENIX)).toBeNull();
  });
});
