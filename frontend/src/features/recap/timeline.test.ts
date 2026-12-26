import { describe, expect, it } from "vitest";
import type { RecapActivity } from "@/api/adapters";
import { toggleKind, usableKinds } from "@/features/recap/kinds";
import { parsePlaces } from "@/features/recap/places/places";
import { buildRecap } from "@/features/recap/recapModel";
import { encodePolyline } from "@/features/recap/files/track";
import { beatAt, cameraAt, timelineOf, timelineTotals } from "@/features/recap/timeline";

const PLACES = parsePlaces("2529\t5153\tQA\t345\tDoha\n5151\t-13\tGB\t8961\tLondon\n");

/** A small square loop starting at `lat`, `lon`. */
const loop = (lat: number, lon: number) =>
  encodePolyline([
    [lat, lon],
    [lat + 0.005, lon],
    [lat + 0.005, lon + 0.005],
    [lat, lon + 0.005],
    [lat, lon],
  ]);

const activity = (over: Partial<RecapActivity>): RecapActivity => ({
  day: "2026-03-05",
  type: "running",
  distanceM: 5000,
  movingS: 1800,
  elevationGainM: 20,
  shape: loop(25.29, 51.52),
  ...over,
});

const year = [
  activity({ day: "2026-01-04" }),
  activity({ day: "2026-01-06", type: "treadmill_running", shape: "" }),
  activity({ day: "2026-02-01", name: "Doha Night Marathon", distanceM: 42_195, race: true }),
  activity({ day: "2026-05-10", shape: loop(51.5, -0.12) }),
  activity({ day: "2026-05-12" }),
];

describe("the timeline", () => {
  const model = buildRecap(2026, year, { places: PLACES });
  const timeline = timelineOf(model);

  it("gives a race longer than the rest", () => {
    const [plain, , race] = timeline.beats;
    expect(race?.race).toBe(1);
    expect((race?.to ?? 0) - (race?.from ?? 0)).toBeGreaterThan(
      (plain?.to ?? 0) - (plain?.from ?? 0),
    );
    expect(timeline.races).toBe(1);
  });

  it("lasts at least 15 seconds, and well under a minute however busy the year", () => {
    expect(timeline.duration).toBe(15);
    expect(timeline.finaleFrom).toBeLessThan(timeline.duration);
    const busy = buildRecap(
      2026,
      Array.from({ length: 400 }, () => activity({})),
      { places: PLACES },
    );
    expect(timelineOf(busy).duration).toBeLessThanOrEqual(36);
  });

  it("counts activities, distance and cities as they come", () => {
    expect(timelineTotals(timeline, 0)).toEqual({ count: 0, distanceM: 0, movingS: 0, places: 0 });
    const end = timelineTotals(timeline, timeline.duration);
    expect(end.count).toBe(5);
    expect(end.distanceM).toBeCloseTo(5000 * 4 + 42_195);
    expect(end.places).toBe(2);
  });

  it("names home as where most was done", () => {
    expect(timeline.home).toMatchObject({ name: "Doha", count: 3 });
  });

  it("finds the beat on screen", () => {
    expect(beatAt(timeline, 0)).toBe(-1);
    const third = timeline.beats[2];
    expect(beatAt(timeline, (third?.from ?? 0) + 0.01)).toBe(2);
  });

  it("cuts to London rather than flying there", () => {
    const london = timeline.beats[3];
    const camera = cameraAt(timeline, (london?.from ?? 0) + 0.05);
    const doha = cameraAt(timeline, (london?.from ?? 0) - 0.05);
    // Same place within the cut's sample: either all Doha or all London, nothing between.
    const between = Math.abs(camera.x - doha.x) > 0 && Math.abs(camera.x - doha.x) < 1e5;
    expect(between).toBe(false);
  });
});

describe("picking sports", () => {
  const counts = { run: 10, ride: 0, walk: 3 };

  it("keeps the picked kinds the year has", () => {
    expect(usableKinds(["run", "ride"], counts)).toEqual(["run"]);
    expect(usableKinds(["ride"], counts)).toEqual(["run", "walk"]);
  });

  it("never drops the last one", () => {
    expect(toggleKind(["walk"], "walk")).toEqual(["walk"]);
    expect(toggleKind(["walk"], "run")).toEqual(["run", "walk"]);
    expect(toggleKind(["run", "walk"], "run")).toEqual(["walk"]);
  });
});
