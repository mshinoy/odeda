import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
  distanceUnit,
  distanceValue,
  elevationValue,
  formatMinSec,
  formatDistance,
  formatElevation,
  formatKmh,
  formatKmhBare,
  formatPace,
  formatPaceBare,
  formatSpeed,
  formatSportSpeed,
  formatTemperature,
  formatTemperatureBand,
  MISSING,
  paceValue,
  setUnitSystem,
} from "@/lib/format";

// Every expected value below is worked out by hand from 1 mile = 1.609344 km = 1609.344 m
// and 1 foot = 0.3048 m, not read back from the code.

describe("metric stays the default", () => {
  it("is km, /km, km/h, m and °C until told otherwise", () => {
    expect(formatDistance(21097.5)).toBe("21.1 km");
    expect(formatPace(300)).toBe("5:00 /km");
    expect(formatSpeed(5)).toBe("18.0 km/h");
    expect(formatElevation(100)).toBe("100 m");
    expect(formatTemperature(22)).toBe("22°C");
    expect(distanceUnit()).toBe("km");
  });
});

describe("imperial", () => {
  beforeEach(() => setUnitSystem("imperial"));
  afterEach(() => setUnitSystem("metric"));

  it("shows a half marathon as 13.1 mi", () => {
    // 21097.5 m / 1609.344 = 13.1094 mi
    expect(formatDistance(21097.5)).toBe("13.1 mi");
    expect(distanceUnit()).toBe("mi");
  });

  it("shows 5:00 /km as 8:03 /mi", () => {
    // 300 s/km * 1.609344 = 482.80 s/mi = 8:02.8, which rounds to 8:03.
    expect(formatPace(300)).toBe("8:03 /mi");
    expect(formatPaceBare(300)).toBe("8:03");
  });

  it("rolls 7:59.6 over to 8:00, never 7:60", () => {
    // 479.6 s per mile is 298.0 s/km; 298.0 * 1.609344 = 479.6.
    expect(formatPace(479.6 / 1.609344)).toBe("8:00 /mi");
    expect(formatMinSec(479.6)).toBe("8:00");
  });

  it("keeps the exact conversion factors", () => {
    expect(paceValue(1000 / 1.609344)).toBeCloseTo(1000, 9);
    expect(distanceValue(1609.344)).toBe(1);
  });

  it("shows 100 m of climb as 328 ft", () => {
    // 100 / 0.3048 = 328.08
    expect(formatElevation(100)).toBe("328 ft");
    expect(elevationValue(0.3048)).toBeCloseTo(1, 12);
  });

  it("shows 22°C as 72°F and 0°C as 32°F", () => {
    // 22 * 9 / 5 + 32 = 71.6
    expect(formatTemperature(22)).toBe("72°F");
    expect(formatTemperature(0)).toBe("32°F");
    expect(formatTemperature(-40)).toBe("-40°F");
  });

  it("shows 16.09344 km/h as 10.0 mph", () => {
    expect(formatKmh(16.09344)).toBe("10.0 mph");
    expect(formatKmhBare(16.09344)).toBe("10.0");
    // 5 m/s = 18 km/h = 11.18 mph
    expect(formatSpeed(5)).toBe("11.2 mph");
  });

  it("says miles for short and long distances", () => {
    expect(formatDistance(1609.344)).toBe("1.0 mi");
    expect(formatDistance(402.336)).toBe("0.25 mi");
    expect(formatDistance(160934.4)).toBe("100 mi");
    expect(formatDistance(10000)).toBe("6.2 mi");
    expect(formatDistance(30)).toBe("98 ft");
  });

  it("puts pace on foot in min/mile and a bike in mph", () => {
    expect(formatSportSpeed(1000 / 300, "run")).toBe("8:03 /mi");
    expect(formatSportSpeed(10, "ride")).toBe("22.4 mph");
  });

  it("still shows a missing value as a dash", () => {
    for (const out of [
      formatDistance(null),
      formatPace(undefined),
      formatTemperature(Number.NaN),
      formatElevation(null),
    ]) {
      expect(out).toBe(MISSING);
    }
  });
});

describe("temperature bands", () => {
  it("words the same band in either unit", () => {
    expect(formatTemperatureBand(null, 20)).toBe("under 20 °C");
    expect(formatTemperatureBand(20, 26)).toBe("20 to 26 °C");
    expect(formatTemperatureBand(32, null)).toBe("32 °C and over");
    setUnitSystem("imperial");
    try {
      // 20 °C is 68 °F, 26 °C is 78.8 (79), 32 °C is 89.6 (90).
      expect(formatTemperatureBand(null, 20)).toBe("under 68 °F");
      expect(formatTemperatureBand(20, 26)).toBe("68 to 79 °F");
      expect(formatTemperatureBand(32, null)).toBe("90 °F and over");
    } finally {
      setUnitSystem("metric");
    }
  });
});
