// The "dial" style's places, clock and camera, kept apart from the canvas so they can be
// tested. The year is told place by place: starts within a short drive of one another are one
// place, shown in a round map that stays put while its routes are drawn; moving to the next
// place is a turn of a globe; the close is the year's biggest event.
import {
  drawFor,
  grown,
  perLength,
  SLOT_CEILING_S,
  spare,
  type ChosenSeconds,
} from "@/features/recap/pacing";
import { countryName } from "@/features/recap/places/places";
import type { Point, RecapItem, RecapKind, RecapModel } from "@/features/recap/recapModel";
import { mercator } from "@/features/recap/timeline";

const INTRO_S = 0.8;
const ORDINARY_S = 11;
const ORDINARY_MAX_S = 22;
const SLOT_MIN_S = 0.07;
const SLOT_MAX_S = 0.6;
const DRAW_MAX_S = 0.8;
const MOVE_S = 1.3;
/** All the moves between places together, at most. */
const MOVES_MAX_S = 6;
const FINALE_S = 4.5;
const SHORTEST_S = 15;
/** In a chosen length, a turn of the globe needs this long to be followed... */
const MOVE_READ_S = 0.7;
/** ...and the turns may take this share of the video; the shorter hops past it are cuts. */
const MOVES_SHARE = 0.3;
/** Starts closer than this to a place's first start belong to it. */
const PLACE_KM = 60;
/** A place's map is never closer than this across, in metres. */
const VIEW_MIN_M = 1500;
/** Nor is the close on the biggest event. */
export const CLOSE_MIN_M = 1500;

export interface DialPlace {
  /** "DOHA", or the country where no city is near. */
  name: string;
  /** "Qatar". */
  country: string;
  /** Where its map is centred, [lat, lon], and half its width on the Mercator plane. */
  centre: Point;
  x: number;
  y: number;
  half: number;
  /** Everything any of its views will show, for a map image under them all. */
  cover: { centre: Point; x: number; y: number; half: number };
}

export type DialBeat =
  | {
      kind: "item";
      item: RecapItem;
      /** Index into `places`, or -1 before any place is known (indoors first). */
      place: number;
      from: number;
      to: number;
      draw: number;
    }
  | { kind: "move"; fromPlace: number; toPlace: number; from: number; to: number };

/** A route on the Mercator plane. */
export interface DialRoute {
  pieces: Point[][];
  x: number;
  y: number;
  half: number;
}

export interface Dial {
  beats: DialBeat[];
  places: DialPlace[];
  /** Each item's route on the plane and its place, by index in `model.items`. */
  routes: (DialRoute | null)[];
  placeOf: number[];
  /** What a place's map shows once each item is drawn: all its routes so far, by item. */
  views: ({ x: number; y: number; half: number } | null)[];
  /** The year's biggest event: the longest race, or else the longest activity. */
  biggest: number | null;
  finaleFrom: number;
  duration: number;
  /** How long an activity is on screen. */
  slot: number;
}

/** What a dial shows, whatever its length: its maps depend on nothing else. */
type DialGround = Omit<Dial, "beats" | "finaleFrom" | "duration" | "slot">;

const toRad = Math.PI / 180;
/** Kilometres between two points. */
function apart([aLat, aLon]: Point, [bLat, bLon]: Point) {
  const x = (bLon - aLon) * toRad * Math.cos(((aLat + bLat) / 2) * toRad);
  const y = (bLat - aLat) * toRad;
  return Math.hypot(x, y) * 6371;
}

function route(item: RecapItem): DialRoute | null {
  const shape = item.shape;
  if (!shape) return null;
  const [x, y] = mercator(shape.centre);
  const k = 1 / Math.cos(shape.centre[0] * toRad);
  return {
    pieces: shape.pieces.map((piece) => piece.map(([px, py]): Point => [x + px * k, y + py * k])),
    x,
    y,
    half: (Math.max(shape.width, shape.height) / 2) * k,
  };
}

/** The bulk of some routes: their box with a tenth trimmed off each side. */
export function frame(routes: readonly DialRoute[], minHalf: number) {
  const trimmed = (values: number[], low: boolean) => {
    const sorted = values.sort((a, b) => a - b);
    const at = routes.length >= 10 ? Math.floor(sorted.length * 0.1) : 0;
    return (low ? sorted[at] : sorted[sorted.length - 1 - at]) ?? 0;
  };
  const minX = trimmed(
    routes.map((r) => r.x - r.half),
    true,
  );
  const maxX = trimmed(
    routes.map((r) => r.x + r.half),
    false,
  );
  const minY = trimmed(
    routes.map((r) => r.y - r.half),
    true,
  );
  const maxY = trimmed(
    routes.map((r) => r.y + r.half),
    false,
  );
  return {
    x: (minX + maxX) / 2,
    y: (minY + maxY) / 2,
    // A circle round the box, with a little room.
    half: Math.max(Math.hypot(maxX - minX, maxY - minY) / 2 / 0.92, minHalf),
  };
}

/** Back from the Mercator plane to degrees. */
export function degrees(x: number, y: number): Point {
  const lon = x / 6_378_137 / toRad;
  const lat = (2 * Math.atan(Math.exp(-y / 6_378_137)) - Math.PI / 2) / toRad;
  return [lat, lon];
}

const grounds = new WeakMap<RecapModel, DialGround>();

function groundOf(model: RecapModel): DialGround {
  const known = grounds.get(model);
  if (known) return known;
  const items = model.items;
  const routes = items.map(route);

  // Places: each start joins the first place whose first start is near, or makes a new one.
  const anchors: Point[] = [];
  const members: number[][] = [];
  const placeOf = items.map((item, i) => {
    const start = item.shape?.start;
    if (!start) return -1;
    const near = anchors.findIndex((anchor) => apart(anchor, start) <= PLACE_KM);
    if (near >= 0) {
      members[near]?.push(i);
      return near;
    }
    anchors.push(start);
    members.push([i]);
    return anchors.length - 1;
  });
  const places = members.map((indexes): DialPlace => {
    const named = new Map<string, number>();
    let country = "";
    for (const i of indexes) {
      const place = items[i]?.place;
      if (!place) continue;
      named.set(place.name, (named.get(place.name) ?? 0) + 1);
      country ||= place.country;
    }
    const name = [...named].sort((a, b) => b[1] - a[1])[0]?.[0];
    const view = frame(
      indexes.map((i) => routes[i]).filter((r): r is DialRoute => r !== null && r !== undefined),
      VIEW_MIN_M / 2,
    );
    return {
      name: name ?? (country ? countryName(country) : ""),
      country: country ? countryName(country) : "",
      centre: degrees(view.x, view.y),
      ...view,
      cover: { centre: degrees(view.x, view.y), ...view },
    };
  });

  const views = items.map((): { x: number; y: number; half: number } | null => null);
  members.forEach((indexes, p) => {
    const so: DialRoute[] = [];
    let [minX, maxX, minY, maxY] = [Infinity, -Infinity, Infinity, -Infinity];
    for (const i of indexes) {
      const r = routes[i];
      if (!r) continue;
      so.push(r);
      const view = frame(so, VIEW_MIN_M / 2);
      views[i] = view;
      // The close may show this route alone, so its own view counts too.
      for (const v of [view, frame([r], CLOSE_MIN_M / 2)]) {
        [minX, maxX] = [Math.min(minX, v.x - v.half), Math.max(maxX, v.x + v.half)];
        [minY, maxY] = [Math.min(minY, v.y - v.half), Math.max(maxY, v.y + v.half)];
      }
    }
    const place = places[p];
    if (place && Number.isFinite(minX)) {
      const [x, y] = [(minX + maxX) / 2, (minY + maxY) / 2];
      place.cover = { centre: degrees(x, y), x, y, half: Math.max(maxX - minX, maxY - minY) / 2 };
    }
  });

  const longest = (pool: number[]) =>
    pool.reduce<number | null>(
      (best, i) =>
        best === null || (items[i]?.distanceM ?? 0) > (items[best]?.distanceM ?? 0) ? i : best,
      null,
    );
  const all = items.map((_, i) => i);
  const biggest = longest(all.filter((i) => items[i]?.race)) ?? longest(all);

  const ground = { places, routes, placeOf, views, biggest };
  grounds.set(model, ground);
  return ground;
}

interface Clock {
  intro: number;
  slot: number;
  draw: number;
  /** How long the globe turns before each item: 0 for no turn. */
  moves: ReadonlyMap<number, number>;
  duration: (end: number) => number;
}

/** The items that start somewhere other than where the last one was, and how far off. */
function hops({ placeOf, places }: DialGround): { item: number; km: number }[] {
  const found: { item: number; km: number }[] = [];
  let here = -1;
  placeOf.forEach((p, item) => {
    if (p < 0) return;
    const [a, b] = [places[here], places[p]];
    if (a && b && p !== here) found.push({ item, km: apart(a.centre, b.centre) });
    here = p;
  });
  return found;
}

/** As long as the year needs: one slot per activity, a turn of the globe between places. */
function autoClock(n: number, ground: DialGround): Clock {
  const slot = n
    ? Math.min(SLOT_MAX_S, Math.max(Math.min(SLOT_MIN_S, ORDINARY_MAX_S / n), ORDINARY_S / n))
    : 0;
  const moves = hops(ground);
  const moveS = Math.min(MOVE_S, MOVES_MAX_S / moves.length);
  return {
    intro: INTRO_S,
    slot,
    draw: Math.min(DRAW_MAX_S, slot),
    moves: new Map(moves.map(({ item }) => [item, moveS])),
    duration: (end) => Math.max(SHORTEST_S, Math.ceil(end + FINALE_S)),
  };
}

/** The year in exactly the seconds chosen. */
function chosenClock(n: number, ground: DialGround, length: ChosenSeconds): Clock {
  const intro = grown(length, 0.5, 1);
  const room = length - intro - grown(length, 3.5, 6.5);
  const forMoves = spare(room, n, MOVES_SHARE);
  const turns = hops(ground)
    .sort((a, b) => b.km - a.km)
    .slice(0, Math.floor(forMoves / MOVE_READ_S));
  const moveS = turns.length ? Math.min(grown(length, 1, 2), forMoves / turns.length) : 0;
  const slot = Math.min(SLOT_CEILING_S, (room - moveS * turns.length) / Math.max(n, 1));
  return {
    intro,
    slot,
    draw: drawFor(slot),
    moves: new Map(turns.map(({ item }) => [item, moveS])),
    duration: () => length,
  };
}

/** The model's dial at a length, worked out once. */
export const dialOf = perLength((model: RecapModel, length): Dial => {
  const ground = groundOf(model);
  const n = model.items.length;
  const clock = length === "auto" ? autoClock(n, ground) : chosenClock(n, ground, length);
  const beats: DialBeat[] = [];
  let at = clock.intro;
  let here = -1;
  model.items.forEach((item, i) => {
    const p = ground.placeOf[i] ?? -1;
    const moveS = clock.moves.get(i);
    if (moveS) {
      beats.push({ kind: "move", fromPlace: here, toPlace: p, from: at, to: at + moveS });
      at += moveS;
    }
    if (p >= 0) here = p;
    beats.push({
      kind: "item",
      item,
      place: here,
      from: at,
      to: at + clock.slot,
      draw: clock.draw,
    });
    at += clock.slot;
  });
  return { ...ground, beats, finaleFrom: at, duration: clock.duration(at), slot: clock.slot };
});

/** The beat on screen at `t`, or -1 before the first. */
export function dialBeatAt(dial: Dial, t: number): number {
  let [low, high, found] = [0, dial.beats.length - 1, -1];
  while (low <= high) {
    const middle = (low + high) >> 1;
    if ((dial.beats[middle]?.from ?? Infinity) <= t) {
      found = middle;
      low = middle + 1;
    } else high = middle - 1;
  }
  return found;
}

export interface DialTotals {
  count: number;
  distanceM: number;
  movingS: number;
  elevationGainM: number;
  byKind: Record<RecapKind, { count: number; distanceM: number }>;
  /** Days with something done so far ("2026-03-05"), and the day on screen. */
  days: Map<string, RecapKind>;
  today: string | null;
  /** Routes drawn so far at each place. */
  routesAt: number[];
}

/** The counters at `t`: an activity counts once on screen, its distance as it draws. */
export function dialTotals(dial: Dial, t: number): DialTotals {
  const totals: DialTotals = {
    count: 0,
    distanceM: 0,
    movingS: 0,
    elevationGainM: 0,
    byKind: {
      run: { count: 0, distanceM: 0 },
      ride: { count: 0, distanceM: 0 },
      walk: { count: 0, distanceM: 0 },
    },
    days: new Map(),
    today: null,
    routesAt: dial.places.map(() => 0),
  };
  for (const beat of dial.beats) {
    if (beat.from > t) break;
    if (beat.kind !== "item") continue;
    const f = beat.draw > 0 ? Math.min(1, (t - beat.from) / beat.draw) : 1;
    const item = beat.item;
    totals.count += 1;
    totals.distanceM += item.distanceM * f;
    totals.movingS += item.movingS * f;
    totals.elevationGainM += item.elevationGainM * f;
    totals.byKind[item.kind].count += 1;
    totals.byKind[item.kind].distanceM += item.distanceM * f;
    if (!totals.days.has(item.day)) totals.days.set(item.day, item.kind);
    totals.today = item.day;
    if (item.shape && beat.place >= 0)
      totals.routesAt[beat.place] = (totals.routesAt[beat.place] ?? 0) + 1;
  }
  return totals;
}
