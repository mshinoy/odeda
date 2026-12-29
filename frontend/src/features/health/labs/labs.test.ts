// Made-up results only.
import { describe, expect, it } from "vitest";
import type { LabResult, LabTest } from "@/api/queries/useLabs";
import { labBounds, labSeries } from "@/charts/health/buildLabOption";
import { changeText, dayFromFilename, targetText } from "@/features/health/labs/labText";

const result = (day: string, value: string, over: Partial<LabResult> = {}): LabResult => ({
  id: 1,
  day,
  value: Number.isNaN(Number(value)) ? null : Number(value),
  value_text: value,
  unit: "mg/dL",
  reference: "<130",
  source: "",
  ref_low: null,
  ref_high: 130,
  status: null,
  ...over,
});

const test = (results: LabResult[], change: number | null = null): LabTest => ({
  test: "Zeta",
  latest: results[results.length - 1] as LabResult,
  previous: results[results.length - 2] ?? null,
  change,
  target: null,
  charted: true,
  results,
});

describe("labSeries", () => {
  it("draws numbers in the latest unit and counts the rest", () => {
    const series = labSeries(
      test([
        result("2026-01-01", "3", { unit: "mmol/L" }),
        result("2026-02-01", "Negative"),
        result("2026-03-01", "120"),
      ]),
    );
    expect(series.points.map((p) => p.value)).toEqual([120]);
    expect(series.omitted).toBe(2);
  });

  it("shades the newest range the lab printed", () => {
    const series = labSeries(
      test([
        result("2026-01-01", "120"),
        result("2026-02-01", "110", { reference: "", ref_high: null }),
      ]),
    );
    expect(series.range).toEqual({ low: null, high: 130, text: "<130" });
  });
});

describe("labBounds", () => {
  it("pads the span and never goes below zero", () => {
    expect(labBounds([100, 200])).toEqual({ min: 85, max: 215 });
    expect(labBounds([1, 101]).min).toBe(0);
  });
});

describe("lab text", () => {
  it("signs a change with the decimals the lab used", () => {
    expect(
      changeText(test([result("2026-01-01", "4.50"), result("2026-02-01", "4.2")], -0.3)),
    ).toBe("−0.30");
  });

  it("says which way a target points and reads a date off a file name", () => {
    expect(targetText({ kind: "max", value: 100, unit: "mg/dL" })).toBe("Under 100");
    expect(dayFromFilename("2026-03-04-scan.pdf")).toBe("2026-03-04");
    expect(dayFromFilename("scan.pdf")).toBeNull();
  });
});
