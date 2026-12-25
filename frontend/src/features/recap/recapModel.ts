// What the recap is made of, worked out once: the runs, rides and walks of a year in order,
// each with its route's shape and the moment it is drawn. No canvas here, so it can be tested.
import type { RecapActivity } from "@/api/adapters";
import { activityKind } from "@/lib/activityKind";
import { decodePolylinePieces } from "@/lib/polyline";
import { placeOf, type Found, type Places } from "@/features/recap/places/places";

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
  /** Where the middle and the start are on the globe, [lat, lon] in degrees. */
  centre: Point;
  start: Point;
}

export interface RecapItem {
  kind: RecapKind;
  /** "2026-03-05". */
  day: string;
  name: string;
  race: boolean;
  /** 0 is January. */
  month: number;
  distanceM: number;
  movingS: number;
  elevationGainM: number;
  shape: Shape | null;
  startS: number;
  /** The city it started in, once the list of places is in; null without GPS or far out. */
  place?: Found | null;
}

export interface RecapModel {
  year: number;
  /** The kinds asked for, whether or not the year has any. */
  kinds: readonly RecapKind[];
  /** Whether places were looked up. */
  placed: boolean;
  items: RecapItem[];
  /** The items with a route, in order. */
  drawn: (RecapItem & { shape: Shape })[];
  /** The widest route of the year, in metres. */
  widestM: number;
  lastMonth: number;
  highlights: {
    /** The longest of each kind, in metres; 0 for a kind with none. */
    longest: Record<RecapKind, number>;
    topMonth: number | null;
    /** Days with at least one activity. */
    activeDays: number;
  };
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
    centre: [first[0] - (minY + maxY) / 2 / metresPerDegree, first[1] + (minX + maxX) / 2 / east],
    start: first,
  };
}

/** Words in an activity's name that say it was a race, for sources that do not say so. */
const RACE_WORDS =
  /\b(race|marathon|parkrun|ultra|triathlon|duathlon|ironman|70\.3|gran ?fondo|sportive)\b/i;

export const looksLikeRace = (name: string) => RACE_WORDS.test(name);

export interface RecapOptions {
  /** Which kinds to keep; all three when left out. */
  kinds?: readonly RecapKind[];
  /** The cities to name starts by; no places when left out. */
  places?: Places | null;
}

export function buildRecap(
  year: number,
  activities: readonly RecapActivity[],
  options: RecapOptions = {},
): RecapModel {
  const kinds = options.kinds ?? RECAP_KINDS;
  const places = options.places ?? null;
  const counted = activities.flatMap((a) => {
    const kind = activityKind(a.type);
    return (kind === "run" || kind === "ride" || kind === "walk") && kinds.includes(kind)
      ? [{ ...a, kind }]
      : [];
  });
  const step = (DRAW_TO_S - DRAW_FROM_S) / Math.max(counted.length - 1, 1);
  const items: RecapItem[] = counted.map((a, i) => {
    const shape = a.shape ? toShape(a.shape) : null;
    const name = a.name?.trim() ?? "";
    return {
      kind: a.kind,
      day: a.day,
      name,
      race: a.race ?? looksLikeRace(name),
      month: Number(a.day.slice(5, 7)) - 1,
      distanceM: a.distanceM,
      movingS: a.movingS,
      elevationGainM: a.elevationGainM,
      shape,
      startS: DRAW_FROM_S + step * i,
      ...(places && { place: shape ? placeOf(places, shape.start[0], shape.start[1]) : null }),
    };
  });
  const drawn = items.filter((i): i is RecapItem & { shape: Shape } => i.shape !== null);
  const months = Array.from({ length: 12 }, () => 0);
  for (const item of items) months[item.month] = (months[item.month] ?? 0) + item.distanceM;
  const longest = (kind: RecapKind) =>
    Math.max(0, ...items.filter((i) => i.kind === kind).map((i) => i.distanceM));
  const best = Math.max(...months);
  return {
    year,
    kinds,
    placed: places !== null,
    items,
    drawn,
    widestM: Math.max(1, ...drawn.map((i) => Math.max(i.shape.width, i.shape.height))),
    lastMonth: Math.max(0, ...items.map((i) => i.month)),
    highlights: {
      longest: { run: longest("run"), ride: longest("ride"), walk: longest("walk") },
      topMonth: best > 0 ? months.indexOf(best) : null,
      activeDays: new Set(items.map((i) => i.day)).size,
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
