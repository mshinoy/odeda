// The "timeline" style's clock and camera, kept apart from the canvas so they can be tested.
// The year plays one activity after another, each at its real place on the globe: the camera
// glides from route to route, jumps when the next one is somewhere else, and waits on races.
import type { Point, RecapItem, RecapModel } from "@/features/recap/recapModel";

const INTRO_S = 0.8;
const FINALE_S = 3.2;
/** A race holds the screen this long, the others share what is left. */
const RACE_S = 1.6;
/** The most the races may take together, however many there were. */
const RACES_MAX_S = 9.6;
const SLOT_MIN_S = 0.07;
const SLOT_MAX_S = 0.6;
/** About this long for the ordinary activities, as far as the slot limits allow... */
const ORDINARY_S = 11;
/** ...and never more than this, however busy the year. */
const ORDINARY_MAX_S = 22;
/** Even a quiet year makes a video this long; the close waits. */
const SHORTEST_S = 15;
/** How long a route takes to draw, at most. */
const DRAW_MAX_S = 0.8;
/** How quickly the camera catches up with where it is heading. */
const CAMERA_LAG_S = 0.28;
/** Camera samples per second; frames in between are interpolated. */
const CAMERA_RATE = 30;
/** Never closer than this many metres across, so a track session is not a blur. */
const VIEW_MIN_M = 1000;
/** A route fills this much of the view. */
const VIEW_FILL = 0.62;

export interface Beat {
  item: RecapItem;
  /** When the item takes the screen and when the next one does. */
  from: number;
  to: number;
  /** How long its route takes to draw. */
  draw: number;
  /** Which race of the year this is, from 1, or 0. */
  race: number;
}

/** A route's pieces on a Web Mercator plane, in metres at the equator. */
export interface Placed {
  pieces: Point[][];
  /** The middle, and half the larger side. */
  x: number;
  y: number;
  half: number;
}

export interface Camera {
  x: number;
  y: number;
  /** Half the view's shorter side, in plane units. */
  half: number;
}

export interface Timeline {
  beats: Beat[];
  /** Each beat's route on the plane, or null without GPS. */
  placed: (Placed | null)[];
  races: number;
  duration: number;
  /** When the last beat ends and the finale begins. */
  finaleFrom: number;
  /** Where the year was spent most, for the close. */
  home: { name: string; count: number; distanceM: number } | null;
  cameras: Camera[];
}

const EARTH_M = 6_378_137;

/** Degrees to the Web Mercator plane. */
export function mercator([lat, lon]: Point): Point {
  const phi = (Math.max(-85, Math.min(85, lat)) * Math.PI) / 180;
  return [(EARTH_M * lon * Math.PI) / 180, -EARTH_M * Math.log(Math.tan(Math.PI / 4 + phi / 2))];
}

function place(item: RecapItem): Placed | null {
  const shape = item.shape;
  if (!shape) return null;
  const [x, y] = mercator(shape.centre);
  // A metre on the ground is 1/cos(lat) on the plane.
  const k = 1 / Math.cos((shape.centre[0] * Math.PI) / 180);
  return {
    pieces: shape.pieces.map((piece) => piece.map(([px, py]): Point => [x + px * k, y + py * k])),
    x,
    y,
    half: (Math.max(shape.width, shape.height) / 2) * k,
  };
}

const placeName = (item: RecapItem) => (item.place ? item.place.name : null);

/** The place with the most activities, and what was done there. */
function homeOf(items: readonly RecapItem[]): Timeline["home"] {
  const at = new Map<string, { count: number; distanceM: number }>();
  for (const item of items) {
    const name = placeName(item);
    if (!name) continue;
    const seen = at.get(name) ?? { count: 0, distanceM: 0 };
    at.set(name, { count: seen.count + 1, distanceM: seen.distanceM + item.distanceM });
  }
  let best: Timeline["home"] = null;
  for (const [name, seen] of at) if (!best || seen.count > best.count) best = { name, ...seen };
  return best;
}

/** Where the camera wants to be for a route: on it, with room around. */
const aim = (p: Placed): Camera => ({
  x: p.x,
  y: p.y,
  half: Math.max(p.half / VIEW_FILL, VIEW_MIN_M / 2),
});

/** The camera's way through the year, one sample per 1/CAMERA_RATE s. */
function cameraPath(timeline: Omit<Timeline, "cameras">): Camera[] {
  const { beats, placed, duration, finaleFrom } = timeline;
  const targets: (Camera | null)[] = placed.map((p) => (p ? aim(p) : null));
  // The close: all the routes of home, or of the last place, at once.
  const homeName = timeline.home?.name;
  const last = [...targets].reverse().find((c) => c !== null) ?? null;
  const closing = placed.filter((p, i): p is Placed => {
    if (!p) return false;
    const item = beats[i]?.item;
    if (homeName) return item !== undefined && placeName(item) === homeName;
    return last !== null && Math.hypot(p.x - last.x, p.y - last.y) < 40 * last.half;
  });
  let finale: Camera | null = null;
  if (closing.length) {
    // The bulk of home, not its furthest ride: a tenth trimmed off each side.
    const trimmed = (values: number[], low: boolean) => {
      const sorted = values.sort((a, b) => a - b);
      const at = Math.floor(sorted.length * 0.1);
      return (low ? sorted[at] : sorted[sorted.length - 1 - at]) ?? 0;
    };
    const minX = trimmed(
      closing.map((p) => p.x - p.half),
      true,
    );
    const maxX = trimmed(
      closing.map((p) => p.x + p.half),
      false,
    );
    const minY = trimmed(
      closing.map((p) => p.y - p.half),
      true,
    );
    const maxY = trimmed(
      closing.map((p) => p.y + p.half),
      false,
    );
    finale = {
      x: (minX + maxX) / 2,
      y: (minY + maxY) / 2,
      half: Math.max(maxX - minX, maxY - minY, VIEW_MIN_M) / 2 / 0.9,
    };
  }
  const first = targets.find((c) => c !== null) ?? { x: 0, y: 0, half: VIEW_MIN_M };
  const samples: Camera[] = [];
  let camera = { ...first };
  let beat = 0;
  let goal: Camera = first;
  const step = 1 / CAMERA_RATE;
  const pull = 1 - Math.exp(-step / CAMERA_LAG_S);
  for (let i = 0; i <= Math.ceil(duration * CAMERA_RATE); i++) {
    const t = i * step;
    while (beat < beats.length && (beats[beat]?.from ?? Infinity) <= t) {
      goal = targets[beat] ?? goal;
      beat += 1;
    }
    if (t >= finaleFrom && finale) goal = finale;
    const far = Math.hypot(goal.x - camera.x, goal.y - camera.y);
    // Somewhere else altogether: cut, as a film would, rather than fly over the sea.
    if (far > 6 * Math.max(camera.half, goal.half)) camera = { ...goal };
    else
      camera = {
        x: camera.x + (goal.x - camera.x) * pull,
        y: camera.y + (goal.y - camera.y) * pull,
        half: Math.exp(
          Math.log(camera.half) + (Math.log(goal.half) - Math.log(camera.half)) * pull,
        ),
      };
    samples.push(camera);
  }
  return samples;
}

const timelines = new WeakMap<RecapModel, Timeline>();

/** The model's timeline, worked out once. */
export function timelineOf(model: RecapModel): Timeline {
  const known = timelines.get(model);
  if (known) return known;
  const items = model.items;
  const raceCount = items.filter((i) => i.race).length;
  const raceS = raceCount ? Math.min(RACE_S, RACES_MAX_S / raceCount) : 0;
  const ordinary = items.length - raceCount;
  const slot = ordinary
    ? Math.min(
        SLOT_MAX_S,
        Math.max(Math.min(SLOT_MIN_S, ORDINARY_MAX_S / ordinary), ORDINARY_S / ordinary),
      )
    : 0;
  let at = INTRO_S;
  let races = 0;
  const beats = items.map((item): Beat => {
    const length = item.race ? Math.max(raceS, slot) : slot;
    const beat = {
      item,
      from: at,
      to: at + length,
      draw: Math.min(DRAW_MAX_S, item.race ? length * 0.75 : length),
      race: item.race ? ++races : 0,
    };
    at += length;
    return beat;
  });
  const finaleFrom = at;
  const partial = {
    beats,
    placed: items.map(place),
    races,
    duration: Math.max(SHORTEST_S, Math.ceil(finaleFrom + FINALE_S)),
    finaleFrom,
    home: homeOf(items),
  };
  const timeline = { ...partial, cameras: cameraPath(partial) };
  timelines.set(model, timeline);
  return timeline;
}

/** The camera at `t`, between two samples. */
export function cameraAt(timeline: Timeline, t: number): Camera {
  const f = Math.max(0, t) * CAMERA_RATE;
  const i = Math.min(timeline.cameras.length - 1, Math.floor(f));
  const a = timeline.cameras[i] ?? { x: 0, y: 0, half: VIEW_MIN_M };
  const b = timeline.cameras[i + 1] ?? a;
  const u = f - Math.floor(f);
  // Across a cut the two samples are worlds apart: take the later one, no blend.
  if (Math.hypot(b.x - a.x, b.y - a.y) > 3 * Math.max(a.half, b.half)) return u < 0.5 ? a : b;
  return {
    x: a.x + (b.x - a.x) * u,
    y: a.y + (b.y - a.y) * u,
    half: a.half + (b.half - a.half) * u,
  };
}

/** The beat on screen at `t`: its index, or -1 before the first. */
export function beatAt(timeline: Timeline, t: number): number {
  let low = 0;
  let high = timeline.beats.length - 1;
  let found = -1;
  while (low <= high) {
    const middle = (low + high) >> 1;
    if ((timeline.beats[middle]?.from ?? Infinity) <= t) {
      found = middle;
      low = middle + 1;
    } else high = middle - 1;
  }
  return found;
}

/** How far a beat's route is drawn at `t`, 0 to 1. */
export const drawn = (beat: Beat, t: number) =>
  beat.draw > 0 ? Math.min(1, Math.max(0, (t - beat.from) / beat.draw)) : t >= beat.from ? 1 : 0;

export interface TimelineTotals {
  count: number;
  distanceM: number;
  movingS: number;
  places: number;
}

/** The counters at `t`: an activity counts once it is on screen, its distance as it draws. */
export function timelineTotals(timeline: Timeline, t: number): TimelineTotals {
  const totals = { count: 0, distanceM: 0, movingS: 0, places: 0 };
  const seen = new Set<string>();
  for (const beat of timeline.beats) {
    if (beat.from > t) break;
    const f = drawn(beat, t);
    totals.count += 1;
    totals.distanceM += beat.item.distanceM * f;
    totals.movingS += beat.item.movingS * f;
    const name = beat.item.place ? `${beat.item.place.name} ${beat.item.place.country}` : null;
    if (name) seen.add(name);
  }
  totals.places = seen.size;
  return totals;
}
