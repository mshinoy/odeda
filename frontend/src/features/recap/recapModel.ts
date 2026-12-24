// What the recap is made of, worked out once: the runs, rides and walks of a year in order,
// each with its route's shape and the moment it is drawn. No canvas here, so it can be tested.
import type { RecapActivity } from "@/api/adapters";
import { activityKind } from "@/lib/activityKind";
import { decodePolylinePieces } from "@/lib/polyline";

export type RecapKind = "run" | "ride" | "walk";
export const RECAP_KINDS: readonly RecapKind[] = ["run", "ride", "walk"];

export const DURATION_S = 15;
export const FPS = 30;
/** The first and last moments a route starts being drawn, and how long one takes. */
export const DRAW_FROM_S = 0.6;
export const DRAW_TO_S = 11.9;
export const DRAW_S = 0.6;
/** When the last figures give way to the year's highlights. */
export const HIGHLIGHTS_FROM_S = 13;

export type Point = readonly [number, number];

/** A route around the middle of its own bounding box: x east, y down, in metres. */
export interface Shape {
  pieces: Point[][];
  width: number;
  height: number;
  /** The furthest point from the middle. */
  radius: number;
}

export interface RecapItem {
  kind: RecapKind;
  /** 0 is January. */
  month: number;
  distanceM: number;
  movingS: number;
  elevationGainM: number;
  shape: Shape | null;
  startS: number;
}

export interface RecapModel {
  year: number;
  items: RecapItem[];
  /** The items with a route, in order. */
  drawn: (RecapItem & { shape: Shape })[];
  /** The widest route of the year, in metres. */
  widestM: number;
  lastMonth: number;
  highlights: { longestRunM: number; longestRideM: number; topMonth: number | null };
}

export function toShape(encoded: string): Shape | null {
  const pieces = decodePolylinePieces(encoded).filter((piece) => piece.length > 1);
  const first = pieces[0]?.[0];
  if (!first) return null;
  const metresPerDegree = 111_320;
  const east = metresPerDegree * Math.cos((first[0] * Math.PI) / 180);
  const flat = pieces.map((piece) =>
    piece.map(([lat, lon]): Point => [(lon - first[1]) * east, (first[0] - lat) * metresPerDegree]),
  );
  const xs = flat.flat().map((p) => p[0]);
  const ys = flat.flat().map((p) => p[1]);
  const [minX, maxX] = [Math.min(...xs), Math.max(...xs)];
  const [minY, maxY] = [Math.min(...ys), Math.max(...ys)];
  const centred = flat.map((piece) =>
    piece.map(([x, y]): Point => [x - (minX + maxX) / 2, y - (minY + maxY) / 2]),
  );
  return {
    pieces: centred,
    width: Math.max(maxX - minX, 1),
    height: Math.max(maxY - minY, 1),
    radius: Math.max(...centred.flat().map(([x, y]) => Math.hypot(x, y)), 1),
  };
}

export function buildRecap(year: number, activities: readonly RecapActivity[]): RecapModel {
  const counted = activities.flatMap((a) => {
    const kind = activityKind(a.type);
    return kind === "run" || kind === "ride" || kind === "walk" ? [{ ...a, kind }] : [];
  });
  const step = (DRAW_TO_S - DRAW_FROM_S) / Math.max(counted.length - 1, 1);
  const items: RecapItem[] = counted.map((a, i) => ({
    kind: a.kind,
    month: Number(a.day.slice(5, 7)) - 1,
    distanceM: a.distanceM,
    movingS: a.movingS,
    elevationGainM: a.elevationGainM,
    shape: a.shape ? toShape(a.shape) : null,
    startS: DRAW_FROM_S + step * i,
  }));
  const drawn = items.filter((i): i is RecapItem & { shape: Shape } => i.shape !== null);
  const months = Array.from({ length: 12 }, () => 0);
  for (const item of items) months[item.month] = (months[item.month] ?? 0) + item.distanceM;
  const longest = (kind: RecapKind) =>
    Math.max(0, ...items.filter((i) => i.kind === kind).map((i) => i.distanceM));
  const best = Math.max(...months);
  return {
    year,
    items,
    drawn,
    widestM: Math.max(1, ...drawn.map((i) => Math.max(i.shape.width, i.shape.height))),
    lastMonth: Math.max(0, ...items.map((i) => i.month)),
    highlights: {
      longestRunM: longest("run"),
      longestRideM: longest("ride"),
      topMonth: best > 0 ? months.indexOf(best) : null,
    },
  };
}

/** How far through being drawn an item is at `t`, 0 to 1. */
export function progress(item: RecapItem, t: number): number {
  return Math.min(1, Math.max(0, (t - item.startS) / DRAW_S));
}

export interface Totals {
  count: number;
  distanceM: number;
  movingS: number;
  elevationGainM: number;
  byKind: Record<RecapKind, number>;
}

/** The counters at `t`: each activity counts up while its route is drawn. */
export function totalsAt(model: RecapModel, t: number): Totals {
  const totals: Totals = {
    count: 0,
    distanceM: 0,
    movingS: 0,
    elevationGainM: 0,
    byKind: { run: 0, ride: 0, walk: 0 },
  };
  for (const item of model.items) {
    const f = progress(item, t);
    if (f <= 0) continue;
    totals.count += 1;
    totals.distanceM += item.distanceM * f;
    totals.movingS += item.movingS * f;
    totals.elevationGainM += item.elevationGainM * f;
    totals.byKind[item.kind] += item.distanceM * f;
  }
  return totals;
}

/** All through January it is still last year's recap that people are making. */
export const seasonYear = (today = new Date()) =>
  today.getFullYear() - (today.getMonth() === 0 ? 1 : 0);

/** The year a recap opens on, from those with data (newest first). */
export function defaultYear(years: number[], today = new Date()): number | undefined {
  const season = seasonYear(today);
  return today.getMonth() === 0 && years.includes(season) ? season : years[0];
}
