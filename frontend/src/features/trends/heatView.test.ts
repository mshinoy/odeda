import { describe, expect, it } from "vitest";
import type { WeatherEffect } from "@/api/queries/useWeatherEffect";
import { adjustedFor, adjustedLine, costAt, heatAnswer } from "@/features/trends/heatView";

const slope = (over: Partial<WeatherEffect["pace"]["temp"]> = {}) => ({
  n: 224,
  slope: 2.84,
  se: 0.32,
  t: 8.8,
  usable: true,
  reason: null,
  ...over,
});

function effect(over: Partial<WeatherEffect> = {}): WeatherEffect {
  return {
    runs_used: 224,
    temp_range_c: [13.3, 43.6],
    reference_c: 15,
    pace: { temp: slope(), dew_point: slope() },
    hr: { temp: slope({ slope: -0.13, se: 0.06, t: -2.2 }), dew_point: slope({ usable: false }) },
    bands: [],
    adjusted: [
      {
        activity_id: "a",
        day: "2026-11-06",
        temp_c: 30,
        pace_s_per_km: 548,
        adjusted_pace_s_per_km: 505,
      },
      {
        activity_id: "b",
        day: "2026-11-07",
        temp_c: 12,
        pace_s_per_km: 500,
        adjusted_pace_s_per_km: 500,
      },
    ],
    caveats: [],
    ...over,
  };
}

describe("costAt", () => {
  it("is the slope times the degrees above the cool day", () => {
    expect(costAt(3, 35, 15)).toBe(60);
  });
  it("is nothing at or below the cool day", () => {
    expect(costAt(3, 15, 15)).toBe(0);
    expect(costAt(3, 8, 15)).toBe(0);
  });
});

describe("heatAnswer", () => {
  it("says the cost per degree, with the give or take, and an example at 32 °C", () => {
    const a = heatAnswer(effect());
    expect(a.headline).toBe("Every °C above 15 costs you about 2.8 s/km (give or take 0.6).");
    // 17 degrees above 15, at 2.84 s/km each.
    expect(a.example).toBe("At 32 °C that is about 48 s/km slower than on a cool day.");
  });

  it("says heart rate barely moves when it barely does", () => {
    expect(heatAnswer(effect()).heartRate).toContain("barely changes with the heat");
  });

  it("gives the reason when the effect is not shown", () => {
    const a = heatAnswer(
      effect({
        pace: {
          temp: slope({ usable: false, reason: "Needs at least 20 runs." }),
          dew_point: slope(),
        },
      }),
    );
    expect(a.headline).toBe("Needs at least 20 runs.");
    expect(a.example).toBeNull();
  });

  it("does not claim heat helps when the slope runs the wrong way", () => {
    const a = heatAnswer(effect({ pace: { temp: slope({ slope: -1 }), dew_point: slope() } }));
    expect(a.headline).toContain("do not show");
  });
});

describe("adjustedFor", () => {
  it("finds a warm run's cool-day pace", () => {
    const a = adjustedFor(effect(), "a");
    expect(a).toEqual({ pace: 548, adjusted: 505, reference: 15 });
    expect(a && adjustedLine(a)).toContain("at 15 °C");
  });

  it("says nothing for a run at or below the cool day, or an unknown one", () => {
    expect(adjustedFor(effect(), "b")).toBeNull();
    expect(adjustedFor(effect(), "zzz")).toBeNull();
    expect(adjustedFor(undefined, "a")).toBeNull();
  });
});
