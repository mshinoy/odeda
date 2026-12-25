import { describe, expect, it } from "vitest";
import type { RecapActivity } from "@/api/adapters";
import { dialBeatAt, dialOf, dialTotals } from "@/features/recap/dial";
import { mapsNotice, planTiles, tileFor, tileRequest } from "@/features/recap/dialTiles";
import { encodePolyline } from "@/features/recap/files/track";
import { parseLand } from "@/features/recap/places/land";
import { parsePlaces } from "@/features/recap/places/places";
import { buildRecap } from "@/features/recap/recapModel";
import { readMapEnv } from "@/map/basemap";

const PLACES = parsePlaces(
  "2529\t5153\tQA\t345\tDoha\n2542\t5151\tQA\t199\tLusail\n5151\t-13\tGB\t8961\tLondon\n",
);

const loop = (lat: number, lon: number, size = 0.005) =>
  encodePolyline([
    [lat, lon],
    [lat + size, lon],
    [lat + size, lon + size],
    [lat, lon + size],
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
  activity({ day: "2026-01-05", shape: loop(25.42, 51.5) }),
  activity({
    day: "2026-03-01",
    shape: loop(51.5, -0.12),
    name: "London 10K",
    race: true,
    distanceM: 10_000,
  }),
  activity({ day: "2026-03-02", type: "treadmill_running", shape: "" }),
  activity({ day: "2026-05-10", type: "cycling", distanceM: 60_000, shape: loop(25.3, 51.5, 0.2) }),
];

describe("the dial", () => {
  const dial = dialOf(buildRecap(2026, year, { places: PLACES }));

  it("makes one place of starts a short drive apart, named by its usual city", () => {
    expect(dial.places.map((p) => p.name)).toEqual(["Doha", "London"]);
    expect(dial.places[0]?.country).toBe("Qatar");
    expect(dial.placeOf).toEqual([0, 0, 1, -1, 0]);
  });

  it("turns the globe each time the place changes", () => {
    const moves = dial.beats.filter((b) => b.kind === "move");
    expect(moves.map((m) => (m.kind === "move" ? [m.fromPlace, m.toPlace] : null))).toEqual([
      [0, 1],
      [1, 0],
    ]);
  });

  it("keeps an indoor activity at the place before it", () => {
    const indoor = dial.beats.find((b) => b.kind === "item" && !b.item.shape);
    expect(indoor?.kind === "item" && indoor.place).toBe(1);
  });

  it("closes on the longest race, even beside a longer ride", () => {
    expect(dial.biggest).toBe(2);
  });

  it("grows a place's map as its routes come in", () => {
    const [first, second] = [dial.views[0], dial.views[1]];
    expect(second?.half ?? 0).toBeGreaterThan(first?.half ?? 0);
  });

  it("counts by sport, ticks the days and the routes at each place", () => {
    const end = dialTotals(dial, dial.duration);
    expect(end.count).toBe(5);
    expect(end.byKind.ride).toEqual({ count: 1, distanceM: 60_000 });
    expect([...end.days.keys()]).toHaveLength(5);
    expect(end.routesAt).toEqual([3, 1]);
    expect(dialBeatAt(dial, 0)).toBe(-1);
  });
});

describe("real maps", () => {
  const place = dialOf(buildRecap(2026, year, { places: PLACES })).places[0];

  it("asks for the place rounded to about a kilometre, through the proxy when there is one", () => {
    if (!place) throw new Error("no place");
    const env = readMapEnv({ VITE_MAPBOX_PROXY: "/mapbox" });
    const { url, half } = tileRequest(place.cover.centre, place.cover.half, "dark", env);
    expect(url).toMatch(
      /^\/mapbox\/api\/styles\/v1\/mapbox\/dark-v11\/static\/51\.\d{2},25\.\d{2},/,
    );
    expect(url).not.toContain("access_token");
    expect(half).toBeGreaterThanOrEqual(place.cover.half);
  });

  it("plans a wide image per place, sharper ones for close views, within the cap", () => {
    const env = readMapEnv({ VITE_MAPBOX_PROXY: "/mapbox" });
    const dial = dialOf(buildRecap(2026, year, { places: PLACES }));
    const plan = planTiles(dial, "dark", env);
    expect(plan.length).toBeGreaterThanOrEqual(dial.places.length);
    expect(plan.length).toBeLessThanOrEqual(dial.places.length + 8);
    // Every view of a place has an image that covers it.
    dial.views.forEach((view, i) => {
      if (!view) return;
      const mine = plan.filter((t) => t.place === dial.placeOf[i]);
      expect(mine.some((t) => Math.abs(t.x - view.x) + view.half <= t.half * 1.001)).toBe(true);
    });
    // Every URL is rounded to two decimals.
    for (const t of plan) expect(t.url).toMatch(/static\/-?\d+\.\d{2},-?\d+\.\d{2},/);
  });

  it("draws the sharpest image that covers the view", () => {
    const tile = (x: number, half: number) => ({ image: {} as HTMLImageElement, x, y: 0, half });
    const [wide, sharp, aside] = [tile(0, 10_000), tile(0, 1_000), tile(5_000, 500)];
    expect(tileFor([wide, sharp, aside], { x: 0, y: 0, half: 800 })).toBe(sharp);
    expect(tileFor([wide, sharp, aside], { x: 0, y: 0, half: 3_000 })).toBe(wide);
    expect(tileFor([sharp], { x: 0, y: 0, half: 3_000 })).toBe(sharp);
    expect(tileFor(undefined, { x: 0, y: 0, half: 3_000 })).toBeUndefined();
  });

  it("says who learns what", () => {
    expect(mapsNotice(readMapEnv({ VITE_MAPBOX_PROXY: "/mapbox" }))).toMatch(
      /but not your IP address\. The server does not log these requests/,
    );
    expect(mapsNotice(readMapEnv({ VITE_MAPBOX_TOKEN: "pk.x" }))).toMatch(/and your IP address/);
  });
});

describe("the land", () => {
  it("reads rings of tenths of a degree as [lat, lon]", () => {
    expect(parseLand("515 252 516 253 515 254 515 252\n")).toEqual([
      [
        [25.2, 51.5],
        [25.3, 51.6],
        [25.4, 51.5],
        [25.2, 51.5],
      ],
    ]);
  });
});
