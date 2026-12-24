// What any activity file boils down to for the recap, and how a recorded track becomes it.
import type { RecapActivity } from "@/api/adapters";

export interface TrackPoint {
  lat: number | null;
  lon: number | null;
  /** Seconds since 1970, when the file says. */
  time: number | null;
  altitudeM: number | null;
}

/** Figures the file states itself; they are trusted over ones worked out from the points. */
export interface Stated {
  type?: string;
  startS?: number;
  /** Local wall clock minus UTC, when the file knows it. */
  offsetS?: number;
  distanceM?: number;
  movingS?: number;
  elevationGainM?: number;
}

export interface FileActivity extends RecapActivity {
  startS: number;
}

const EARTH_M = 6_371_000;
const MAX_SHAPE_POINTS = 150;
/** Slower than this between two points is standing still. */
const MOVING_MPS = 0.4;
/** A climb counts once it is this far above the last low, so GPS noise adds nothing. */
const CLIMB_STEP_M = 3;

type LatLon = readonly [number, number];

function metres([aLat, aLon]: LatLon, [bLat, bLon]: LatLon): number {
  const rad = Math.PI / 180;
  const x = (bLon - aLon) * rad * Math.cos(((aLat + bLat) / 2) * rad);
  const y = (bLat - aLat) * rad;
  return Math.hypot(x, y) * EARTH_M;
}

/** Douglas–Peucker on a flat projection, then thinned evenly if still too long. */
export function simplify(points: LatLon[], max = MAX_SHAPE_POINTS): LatLon[] {
  if (points.length <= 2) return points;
  const scale = Math.cos(((points[0]?.[0] ?? 0) * Math.PI) / 180);
  const xy = points.map(([lat, lon]) => [lon * scale, lat] as const);
  const xs = xy.map((p) => p[0]);
  const ys = xy.map((p) => p[1]);
  const spread = (values: number[]) =>
    values.reduce((a, b) => Math.max(a, b), -Infinity) -
    values.reduce((a, b) => Math.min(a, b), Infinity);
  const limit = (0.005 * Math.hypot(spread(xs), spread(ys))) ** 2;
  const keep = new Set([0, xy.length - 1]);
  const stack: [number, number][] = [[0, xy.length - 1]];
  for (let span = stack.pop(); span; span = stack.pop()) {
    const [first, last] = span;
    const [ax, ay] = xy[first] ?? [0, 0];
    const [bx, by] = xy[last] ?? [0, 0];
    const [dx, dy] = [bx - ax, by - ay];
    const squared = dx * dx + dy * dy;
    let worst = limit;
    let at = -1;
    for (let i = first + 1; i < last; i++) {
      const [px, py] = xy[i] ?? [0, 0];
      const t = squared ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / squared)) : 0;
      const d = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2;
      if (d > worst) [worst, at] = [d, i];
    }
    if (at !== -1) {
      keep.add(at);
      stack.push([first, at], [at, last]);
    }
  }
  const chosen = [...keep].sort((a, b) => a - b).map((i) => points[i] as LatLon);
  if (chosen.length <= max) return chosen;
  const step = (chosen.length - 1) / (max - 1);
  return Array.from({ length: max }, (_, i) => chosen[Math.round(i * step)] as LatLon);
}

/** Google's encoded polyline, precision 5: the form the recap reads routes in. */
export function encodePolyline(points: readonly LatLon[]): string {
  let out = "";
  let previous = [0, 0];
  for (const point of points) {
    const now = point.map((v) => Math.round(v * 1e5));
    now.forEach((v, i) => {
      const delta = v - (previous[i] ?? 0);
      let value = delta < 0 ? ~(delta << 1) : delta << 1;
      while (value >= 0x20) {
        out += String.fromCharCode((0x20 | (value & 0x1f)) + 63);
        value >>= 5;
      }
      out += String.fromCharCode(value + 63);
    });
    previous = now;
  }
  return out;
}

/** The calendar day of a moment, at the file's own offset or else in this browser's zone. */
function dayOf(startS: number, offsetS: number | undefined): string {
  const offset = offsetS ?? -new Date(startS * 1000).getTimezoneOffset() * 60;
  return new Date((startS + offset) * 1000).toISOString().slice(0, 10);
}

export function summarise(points: readonly TrackPoint[], stated: Stated): FileActivity | null {
  const startS = stated.startS ?? points.find((p) => p.time !== null)?.time ?? null;
  if (startS === null) return null;
  const route: LatLon[] = [];
  let distance = 0;
  let moving = 0;
  let climb = 0;
  let low: number | null = null;
  let previous: { at: LatLon; time: number | null } | null = null;
  for (const point of points) {
    if (point.altitudeM !== null) {
      if (low === null || point.altitudeM < low) low = point.altitudeM;
      else if (point.altitudeM - low >= CLIMB_STEP_M) {
        climb += point.altitudeM - low;
        low = point.altitudeM;
      }
    }
    if (point.lat === null || point.lon === null) continue;
    const at: LatLon = [point.lat, point.lon];
    if (previous) {
      const d = metres(previous.at, at);
      distance += d;
      if (point.time !== null && previous.time !== null) {
        const dt = point.time - previous.time;
        if (dt > 0 && d / dt >= MOVING_MPS) moving += dt;
      }
    }
    route.push(at);
    previous = { at, time: point.time };
  }
  return {
    startS,
    day: dayOf(startS, stated.offsetS),
    type: stated.type ?? "other",
    distanceM: stated.distanceM ?? distance,
    movingS: stated.movingS ?? moving,
    elevationGainM: stated.elevationGainM ?? climb,
    shape: route.length > 1 ? encodePolyline(simplify(route)) : "",
  };
}
