import { afterEach, describe, expect, it } from "vitest";
import {
  MEASURES,
  METRES_PER_FOOT,
  METRES_PER_MILE,
  type Measure,
  UNIT_TABLE,
  convertValue,
  formatBodyWeight,
  formatBodyWeightChange,
  formatDistance,
  formatPace,
  formatPrecipitation,
  formatTemperature,
  formatWind,
  formatSpeed,
  formatElevation,
  normalizeChoices,
  presetChoices,
  presetOf,
  setUnitChoices,
  temperatureDelta,
  toStored,
} from "./format";
import shared from "./unitsTable.json";

// The same file `tests/test_units_table.py` reads: the Python and TypeScript tables must
// both agree with it, so they agree with each other. Every expected number in it was worked
// out by hand from the exact definitions, not read back from either implementation.

const close = (a: number, b: number, rel = 1e-9) =>
  Math.abs(a - b) <= rel * Math.max(1, Math.abs(b)) + 1e-12;

afterEach(() => setUnitChoices(presetChoices("metric")));

describe("the table is the shared file", () => {
  it("is the same object, with the measures the app names", () => {
    expect(Object.keys(UNIT_TABLE)).toEqual([...MEASURES]);
    expect(UNIT_TABLE).toBe(shared.measures);
  });

  it("holds the exact definitions", () => {
    expect(METRES_PER_MILE).toBe(1609.344);
    expect(METRES_PER_FOOT).toBe(0.3048);
    expect(UNIT_TABLE.weight.units.lb?.base_per_unit).toBe(0.45359237);
    expect(UNIT_TABLE.speed.units.mph?.base_per_unit).toBe(0.44704);
    expect(close(UNIT_TABLE.speed.units.kn?.base_per_unit as number, 1852 / 3600, 1e-15)).toBe(
      true,
    );
    expect(close(UNIT_TABLE.speed.units["km/h"]?.base_per_unit as number, 1 / 3.6, 1e-15)).toBe(
      true,
    );
    expect(UNIT_TABLE.rain.units.in?.base_per_unit).toBe(25.4);
    expect(UNIT_TABLE.temperature.units.F).toMatchObject({ scale: 1.8, offset: 32 });
    // A stone is 14 pounds.
    expect(close(UNIT_TABLE.weight.units.st?.base_per_unit as number, 14 * 0.45359237, 1e-15)).toBe(
      true,
    );
  });

  it("has a metric and an imperial preset naming a unit that exists for every measure", () => {
    for (const preset of ["metric", "imperial"] as const) {
      const choices = presetChoices(preset);
      for (const m of MEASURES) expect(UNIT_TABLE[m].units[choices[m]]).toBeDefined();
      expect(presetOf(choices)).toBe(preset);
    }
  });
});

describe("hand-worked cases", () => {
  for (const c of shared.cases) {
    const id = `${c.measure} ${c.base} -> ${c.unit}`;
    it(`${id}`, () => {
      expect(close(convertValue(c.measure as Measure, c.unit, c.base), c.value)).toBe(true);
    });
    it(`${id} and back`, () => {
      expect(close(toStored(c.measure as Measure, c.unit, c.value), c.base)).toBe(true);
    });
  }

  it("round-trips every unit of every measure, including negatives and very large values", () => {
    for (const m of MEASURES) {
      for (const unit of Object.keys(UNIT_TABLE[m].units)) {
        for (const base of [-40, -0.5, 0, 0.001, 1, 7.25, 300, 12345.678, 1e9]) {
          const back = toStored(m, unit, convertValue(m, unit, base));
          expect(Math.abs(back - base)).toBeLessThanOrEqual(
            1e-12 * Math.max(1, Math.abs(base)) + 1e-9,
          );
        }
      }
    }
  });

  it("a temperature difference carries no offset: 10 C apart is 18 F apart", () => {
    expect(convertValue("temperature", "F", 10, true)).toBe(18);
    setUnitChoices(normalizeChoices({ temperature: "F" }));
    expect(temperatureDelta(5)).toBe(9);
  });
});

describe("pace texts, including the 60-second rollover", () => {
  for (const t of shared.pace_texts) {
    it(`${t.seconds_per_km} s/km as ${t.unit} is ${t.text}`, () => {
      setUnitChoices(normalizeChoices({ pace: t.unit }));
      expect(formatPace(t.seconds_per_km)).toBe(t.text);
    });
  }

  it("7:59.6 per mile reads 8:00, never 7:60", () => {
    setUnitChoices(normalizeChoices({ pace: "min/mi" }));
    expect(formatPace(479.6 / 1.609344)).toBe("8:00 /mi");
  });

  it("missing, zero and negative are a dash", () => {
    for (const v of [null, undefined, 0, -3, Number.NaN]) expect(formatPace(v)).toBe("–");
  });
});

describe("each measure is its own choice", () => {
  it("miles beside °C, knots for wind, stone for weight", () => {
    setUnitChoices(
      normalizeChoices({ distance: "mi", wind: "kn", weight: "st", temperature: "C" }),
    );
    expect(formatDistance(8046.72)).toBe("5.0 mi");
    expect(formatPace(300)).toBe("5:00 /km"); // pace untouched
    expect(formatWind(18.52, 0)).toBe("10 kn");
    expect(formatBodyWeight(63.5029318, 1)).toBe("10.0 st");
    expect(formatTemperature(21.6)).toBe("22°C");
    expect(formatSpeed(10)).toBe("36.0 km/h");
  });

  it("wind in metres a second and miles an hour", () => {
    setUnitChoices(normalizeChoices({ wind: "m/s" }));
    expect(formatWind(36, 0)).toBe("10 m/s");
    setUnitChoices(normalizeChoices({ wind: "mph" }));
    expect(formatWind(16.09344, 0)).toBe("10 mph");
  });

  it("rain, climb, weight and temperature", () => {
    setUnitChoices(presetChoices("imperial"));
    expect(formatPrecipitation(25.4)).toBe("1.00 in");
    expect(formatElevation(304.8)).toBe("1,000 ft");
    expect(formatBodyWeight(45.359237, 1)).toBe("100.0 lb");
    expect(formatBodyWeightChange(-0.45359237, 1)).toBe("−1.0 lb");
    expect(formatTemperature(37)).toBe("99°F");
  });

  it("a measure left in the stored unit is shown as stored", () => {
    expect(formatBodyWeightChange(0.04, 1)).toBe("0.0 kg");
    expect(formatBodyWeightChange(1.26, 1)).toBe("+1.3 kg");
    expect(formatDistance(10000)).toBe("10.0 km");
  });
});

describe("saved choices are made safe", () => {
  it("an unknown unit or measure falls back to the preset's, never a guess", () => {
    const got = normalizeChoices({ distance: "furlong", wind: "kn", torque: "nm" }, "imperial");
    expect(got.distance).toBe("mi");
    expect(got.wind).toBe("kn");
    expect(Object.keys(got).sort()).toEqual([...MEASURES].sort());
  });

  it("a mix is not a preset", () => {
    expect(presetOf(normalizeChoices({ distance: "mi" }))).toBeNull();
  });
});
