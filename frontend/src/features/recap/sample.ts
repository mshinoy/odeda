// A made-up year, so the page can show what it makes before anyone adds their own. Every
// route here is invented: loops, blocks and lines from a seeded generator.
import type { RecapActivity } from "@/api/adapters";
import { encodePolyline, simplify } from "@/features/recap/files/track";

export const SAMPLE_YEAR = 2026;

type LatLon = readonly [number, number];

function random(seed: number) {
  let state = seed;
  return () => {
    state = (state * 48_271) % 2_147_483_647;
    return state / 2_147_483_647;
  };
}

/** About a hundred activities, the same every time. */
export function sampleActivities(): RecapActivity[] {
  const next = random(20_261_224);
  const turned = (track: number[][], turn: number) =>
    track.map(([x = 0, y = 0]) => [
      x * Math.cos(turn) - y * Math.sin(turn),
      x * Math.sin(turn) + y * Math.cos(turn),
    ]);
  // Round a few street blocks: a squarish loop with a bite or two out of it.
  const loop = (radius: number) => {
    const [phase, stretch, turn] = [next() * 6, 0.55 + next() * 0.7, next() * Math.PI];
    const square = 0.45 + next() * 0.55;
    const corner = (v: number) => Math.sign(v) * Math.abs(v) ** square;
    const track = Array.from({ length: 90 }, (_, i) => {
      const a = (i / 89) * Math.PI * 2;
      const r = radius * (1 + 0.1 * Math.sin(a * 3 + phase));
      return [corner(Math.cos(a)) * r * stretch, corner(Math.sin(a)) * r];
    });
    return turned(track, turn);
  };
  // A road that bends now and then, ridden out and, for some, partly back.
  const wander = (length: number) => {
    let heading = next() * 6;
    let [x, y] = [0, 0];
    return Array.from({ length: 70 }, () => {
      if (next() < 0.12) heading += (next() - 0.5) * 2.4;
      else heading += (next() - 0.5) * 0.25;
      x += (Math.cos(heading) * length) / 70;
      y += (Math.sin(heading) * length) / 70;
      return [x, y];
    });
  };
  // A few favourite loops, run again and again, as real years have.
  const favourites = [loop(0.008), loop(0.007), loop(0.01)];

  // Home is one city; two trips and three races are elsewhere. The places are real cities,
  // so the timeline can name them; the routes and the races are invented.
  const HOME: LatLon = [9.94, 76.26];
  const TRIPS: { from: number; to: number; at: LatLon }[] = [
    { from: 30, to: 36, at: [10.09, 77.06] },
    { from: 78, to: 83, at: [8.5, 76.95] },
  ];
  const RACES: Record<number, [string, number, number]> = {
    10: ["Harbour Lights Half", 21.1, 0.035],
    33: ["Tea Hills Trail 25K", 25, 0.04],
    80: ["Seafront 10K", 10, 0.022],
  };
  const spots = favourites.map((): LatLon => [(next() - 0.5) * 0.04, (next() - 0.5) * 0.04]);

  return Array.from({ length: 104 }, (_, i): RecapActivity => {
    const day = new Date(Date.UTC(SAMPLE_YEAR, 0, 2 + Math.floor(i * 3.45)));
    const base = TRIPS.find((trip) => i >= trip.from && i <= trip.to)?.at ?? HOME;
    const pick = next();
    const favourite = Math.floor(next() * 3);
    const race = RACES[i];
    const [type, km, track] = race
      ? (["running", race[1], loop(race[2])] as const)
      : pick < 0.06
        ? (["treadmill_running", 5 + next() * 3, []] as const)
        : pick < 0.42
          ? (["running", 5 + next() * 3, favourites[favourite] ?? []] as const)
          : pick < 0.62
            ? (["running", 6 + next() * 12, loop(0.006 + next() * 0.012)] as const)
            : pick < 0.82
              ? (["cycling", 20 + next() * 55, wander(0.2)] as const)
              : (["walking", 2 + next() * 6, wander(0.04)] as const);
    const speed = type === "cycling" ? 6.5 : type === "walking" ? 1.3 : 2.7;
    // A favourite loop is always in the same spot at home; anything else lands nearby.
    const [dLat, dLon] =
      base === HOME && pick >= 0.06 && pick < 0.42 && !race
        ? (spots[favourite] ?? [0, 0])
        : [(next() - 0.5) * 0.05, (next() - 0.5) * 0.05];
    return {
      day: day.toISOString().slice(0, 10),
      type,
      distanceM: km * 1000,
      movingS: (km * 1000) / speed,
      elevationGainM: km * (3 + next() * 8),
      shape: track.length
        ? encodePolyline(
            simplify(
              track.map(([x = 0, y = 0]) => [base[0] + dLat + y, base[1] + dLon + x] as const),
            ),
          )
        : "",
      name: race?.[0] ?? "",
      race: race !== undefined,
    };
  });
}
