import { describe, expect, it } from "vitest";
import type { RaceWeather } from "@/api/queries/useRaceWeather";
import { aboutDuration, weatherView } from "@/features/race/weatherView";

const cost = {
  state: "cost" as const,
  seconds: 177.2 as number | null,
  seconds_warm: 354.4 as number | null,
  per_km_s: 8.4,
  slope_s_per_km_per_c: 2.8,
  reason: null as string | null,
  near_runs: 12,
};

const base: RaceWeather = {
  race: null,
  days_to_go: 36,
  mode: "typical",
  label: "Typical for this date, not a forecast",
  fetched_at: null,
  window: "07:00 to 09:59 local",
  weather: {
    temp_c: 18,
    temp_low_c: 14.8,
    temp_high_c: 21.2,
    dew_point_c: 10,
    humidity_pct: 60,
    wind_kmh: 12,
  },
  years: 15,
  samples: 105,
  cost,
  notes: [],
};

describe("aboutDuration", () => {
  it("rounds to a minute, or to five seconds under a minute and a half", () => {
    expect(aboutDuration(177.2)).toBe("about 3 min");
    expect(aboutDuration(42)).toBe("about 40 s");
  });
});

describe("weatherView", () => {
  it("says what the weather adds, and the warm case", () => {
    const v = weatherView(base);
    if (!v) throw new Error("no view");
    expect(v.conditions).toBe("18°C, 15 to 21 from a cool to a warm morning");
    expect(v.air).toBe("dew point 10°C · humidity 60% · wind 12 km/h");
    expect(v.cost).toBe("Weather adds about 3 min on top, up to about 6 min on a warm morning.");
    expect(v.source).toBe("From 105 mornings over 15 years");
  });

  it("says no heat cost for a cool morning, and for a cost too small to name", () => {
    const none = { ...cost, state: "none" as const, seconds: 0, seconds_warm: null };
    expect(weatherView({ ...base, cost: none })?.cost).toBe("No heat cost expected.");
    const tiny = { ...cost, seconds: 9, seconds_warm: null };
    expect(weatherView({ ...base, cost: tiny })?.cost).toBe("No heat cost expected.");
  });

  it("shows the weather without a cost, and why, when the curve is held back", () => {
    const held = {
      ...cost,
      state: "held_back" as const,
      seconds: null,
      seconds_warm: null,
      reason: "Needs at least 20 runs with weather; there are 3.",
    };
    const v = weatherView({ ...base, cost: held });
    if (!v) throw new Error("no view");
    expect(v.cost).toBe("No weather cost shown. Needs at least 20 runs with weather; there are 3.");
    expect(v.conditions).toContain("18°C");
  });

  it("is null when nothing is kept yet", () => {
    expect(weatherView({ ...base, weather: null, cost: null, mode: null, label: null })).toBeNull();
  });
});
