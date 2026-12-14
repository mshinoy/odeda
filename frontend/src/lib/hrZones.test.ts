import { describe, expect, it } from "vitest";
import {
  formatBand,
  methodLabel,
  setupChanges,
  setupSummary,
  toZoneSetup,
  zoneBands,
  zoneOf,
  type ZoneBand,
  type ZoneSetup,
} from "@/lib/hrZones";

const ROW = {
  zone1_floor: 121,
  zone2_floor: 134,
  zone3_floor: 148,
  zone4_floor: 161,
  zone5_floor: 175,
  max_hr: 188,
  resting_hr: 53,
  lthr_bpm: 163,
  method: "HR_RESERVE",
  resting_auto: 0,
  since_day: "2026-12-14",
};

function known(): ZoneSetup {
  const setup = toZoneSetup(ROW);
  if (!setup) throw new Error("the known setup should parse");
  return setup;
}

describe("toZoneSetup", () => {
  it("reads the known setup", () => {
    expect(known()).toMatchObject({
      floors: [121, 134, 148, 161, 175],
      maxHr: 188,
      restingHr: 53,
      thresholdHr: 163,
      restingAuto: false,
      assumed: false,
    });
  });
  it("is null without a setup, with a missing floor, or floors that do not rise", () => {
    expect(toZoneSetup(null)).toBeNull();
    expect(toZoneSetup({ ...ROW, zone3_floor: null })).toBeNull();
    expect(toZoneSetup({ ...ROW, zone3_floor: 134 })).toBeNull();
  });
  it("keeps an unknown auto-update unknown", () => {
    expect(toZoneSetup({ ...ROW, resting_auto: null })?.restingAuto).toBeNull();
    expect(toZoneSetup({ ...ROW, resting_auto: 1, assumed: true })).toMatchObject({
      restingAuto: true,
      assumed: true,
    });
  });
});

describe("zoneOf", () => {
  const { floors } = known();
  it("puts a heart rate in the zone whose floor it has reached", () => {
    expect(zoneOf(floors, 120)).toBe(0);
    expect(zoneOf(floors, 121)).toBe(1);
    expect(zoneOf(floors, 133.9)).toBe(1);
    expect(zoneOf(floors, 134)).toBe(2);
    expect(zoneOf(floors, 160)).toBe(3);
    expect(zoneOf(floors, 161)).toBe(4);
    expect(zoneOf(floors, 175)).toBe(5);
    expect(zoneOf(floors, 200)).toBe(5);
  });
});

describe("zoneBands", () => {
  it("runs each zone up to one bpm under the next floor, and zone 5 to the max", () => {
    const bands = zoneBands(known());
    expect(bands.map((b) => [b.zone, b.from, b.to])).toEqual([
      [1, 121, 133],
      [2, 134, 147],
      [3, 148, 160],
      [4, 161, 174],
      [5, 175, 188],
    ]);
  });
  it("leaves zone 5 open without a max", () => {
    const bands = zoneBands({ ...known(), maxHr: null });
    expect(bands[4]?.to).toBeNull();
    expect(formatBand(bands[4] as ZoneBand)).toBe("175+ bpm");
    expect(formatBand(bands[2] as ZoneBand)).toBe("148–160 bpm");
  });
});

describe("words", () => {
  it("names the methods", () => {
    expect(methodLabel("HR_RESERVE")).toBe("Heart rate reserve");
    expect(methodLabel("SOMETHING_NEW")).toBe("Something new");
    expect(methodLabel(null)).toBe("Unknown method");
  });
  it("sums the setup up on one line", () => {
    expect(setupSummary(known())).toBe(
      "Heart rate reserve · max 188 bpm · resting 53 bpm (fixed) · threshold 163 bpm",
    );
  });
});

describe("setupChanges", () => {
  it("lists newest first and says how the threshold moved", () => {
    const rows = [
      { ...ROW, lthr_change: null },
      { ...ROW, since_day: "2027-02-01", lthr_bpm: 166, zone4_floor: 163, lthr_change: 3 },
      { ...ROW, since_day: "2027-04-01", lthr_bpm: 164, lthr_change: -2 },
      { ...ROW, since_day: "2027-05-01", lthr_change: 0 },
    ];
    const out = setupChanges(rows);
    expect(out.map((c) => c.sinceDay)).toEqual([
      "2027-05-01",
      "2027-04-01",
      "2027-02-01",
      "2026-12-14",
    ]);
    expect(out.map((c) => c.moved)).toEqual([
      "threshold unchanged",
      "threshold −2 bpm",
      "threshold +3 bpm",
      null,
    ]);
    expect(out[2]?.floors).toBe("121 / 134 / 148 / 163 / 175");
  });
  it("skips a row that is not a usable setup", () => {
    expect(setupChanges([{ ...ROW, zone2_floor: null, lthr_change: null }])).toEqual([]);
    expect(setupChanges([])).toEqual([]);
  });
});
