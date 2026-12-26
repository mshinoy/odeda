// The "timeline" style's clock and camera, kept apart from the canvas so they can be tested.
// The year plays one activity after another, each at its real place on the globe: the camera
// glides from route to route, jumps when the next one is somewhere else, and waits on races.
import {
  drawFor,
  grown,
  perLength,
  SLOT_CEILING_S,
  spare,
  type ChosenSeconds,
} from "@/features/recap/pacing";
import type { Point, RecapItem, RecapModel } from "@/features/recap/recapModel";

const INTRO_S = 0.8;
const FINALE_S = 3.2;
/** A race holds the screen this long, the others share what is left. */
const RACE_S = 1.6;
/** The most the races may take together, however many there were. */
const RACES_MAX_S = 9.6;
/** Each activity gets this long if the year allows, so the camera can keep up... */
const SLOT_EASY_S = 0.3;
const SLOT_MAX_S = 0.6;
/** About this long for the ordinary activities, as far as the slot limits allow... */
const ORDINARY_S = 11;
/** ...but the ordinary ones never take more than this together, however busy the year. */
const ORDINARY_MAX_S = 24;
/** Even a quiet year makes a video this long; the close waits. */
const SHORTEST_S = 15;
/** In a chosen length, a race's name needs this long to be read... */
const RACE_READ_S = 1;
/** ...and the races may take this share of a busy year; the shorter ones past it play as
 * ordinary activities. */
const RACES_SHARE = 0.4;
/** How long a route takes to draw, at most. */
const DRAW_MAX_S = 0.8;
/** How quickly the camera catches up with where it is heading: gliding along, and closing
 * in more slowly still, so the picture never pumps... */
const PAN_LAG_S = 0.3;
const ZOOM_LAG_S = 0.8;
/** ...but out at once for a route bigger than the view, or one far off the middle. */
const OUT_LAG_S = 0.1;
/** The camera frames the routes this long either side of the moment. */
const WINDOW_S = 0.6;
/** Routes within this many area-halves of the one on screen are its neighbourhood. */
const NEIGHBOUR = 2;
/** The usual view takes in this many of the year's typical routes across, and stays within
 * these, so the routes round about stay in sight. */
const AREA_ROUTES = 2.4;
/** Half-widths, in metres. */
const AREA_MIN_M = 900;
const AREA_MAX_M = 10_000;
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
  /** Which race of the year this is, from 1, or 0 when it is not shown as one. */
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
  /** How long an ordinary activity is on screen, or a race where that is all there is. */
  slot: number;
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

/** Where the camera wants to be for a route: on it, at the area's usual closeness, further out
 * only for a route too big for that. */
const aim = (p: Placed, area: number): Camera => ({
  x: p.x,
  y: p.y,
  half: Math.max(p.half / VIEW_FILL, area, VIEW_MIN_M / 2),
});

/** The usual closeness: a typical route of the year (the median) with its neighbours. */
export function areaHalf(placed: readonly (Placed | null)[]): number {
  const halves = placed
    .filter((p): p is Placed => p !== null)
    .map((p) => p.half)
    .sort((a, b) => a - b);
  const typical = halves[Math.floor(halves.length / 2)] ?? AREA_MIN_M;
  return Math.min(AREA_MAX_M, Math.max(AREA_MIN_M, typical * AREA_ROUTES));
}

/** Whether going from one camera to the next is a cut, not a glide: when the next route would
 * start out of the picture, since a beat can be shorter than the camera takes to get there. */
const isCut = (a: Camera, b: Camera, factor = 1) =>
  Math.hypot(b.x - a.x, b.y - a.y) > factor * 1.2 * Math.max(a.half, b.half);

/** The camera's way through the year, one sample per 1/CAMERA_RATE s. */
function cameraPath(timeline: Omit<Timeline, "cameras">): Camera[] {
  const { beats, placed, duration, finaleFrom } = timeline;
  const area = areaHalf(placed);
  const targets: (Camera | null)[] = placed.map((p) => (p ? aim(p, area) : null));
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
  // Each moment frames the routes from a little before to a little after it, in the same town
  // as the one on screen: the camera knows what is coming, so it is already there, and the
  // routes round about stay in sight.
  const withRoute = placed.map((p, i) => (p ? i : -1)).filter((i) => i >= 0);
  const anchorAt = (t: number) => {
    let found = withRoute[0] ?? -1;
    for (const i of withRoute) {
      if ((beats[i]?.from ?? Infinity) > t) break;
      found = i;
    }
    return found;
  };
  const goalAt = (t: number): Camera | null => {
    const anchor = placed[anchorAt(t)];
    if (!anchor) return null;
    let [minX, maxX, minY, maxY] = [
      anchor.x - anchor.half,
      anchor.x + anchor.half,
      anchor.y - anchor.half,
      anchor.y + anchor.half,
    ];
    for (const i of withRoute) {
      const from = beats[i]?.from ?? 0;
      if (from < t - WINDOW_S) continue;
      if (from > t + WINDOW_S) break;
      const p = placed[i];
      // Only what reaches the neighbourhood of the route of the moment.
      if (!p || Math.hypot(p.x - anchor.x, p.y - anchor.y) - p.half > NEIGHBOUR * area) continue;
      [minX, maxX] = [Math.min(minX, p.x - p.half), Math.max(maxX, p.x + p.half)];
      [minY, maxY] = [Math.min(minY, p.y - p.half), Math.max(maxY, p.y + p.half)];
    }
    return {
      x: (minX + maxX) / 2,
      y: (minY + maxY) / 2,
      half: Math.max(Math.max(maxX - minX, maxY - minY) / 2 / VIEW_FILL, area, VIEW_MIN_M / 2),
    };
  };
  const first = goalAt(0) ?? { x: 0, y: 0, half: VIEW_MIN_M };
  const samples: Camera[] = [];
  let camera = { ...first };
  const step = 1 / CAMERA_RATE;
  const pan = 1 - Math.exp(-step / PAN_LAG_S);
  const zoomIn = 1 - Math.exp(-step / ZOOM_LAG_S);
  const out = 1 - Math.exp(-step / OUT_LAG_S);
  for (let i = 0; i <= Math.ceil(duration * CAMERA_RATE); i++) {
    const t = i * step;
    const goal = (t >= finaleFrom && finale) || goalAt(t) || camera;
    // Somewhere else altogether: cut, as a film would, rather than fly over the sea.
    if (isCut(camera, goal)) camera = { ...goal };
    else {
      const wider = goal.half > camera.half * 1.15;
      const offside = Math.hypot(goal.x - camera.x, goal.y - camera.y) > camera.half * 0.4;
      const move = wider || offside ? out : pan;
      const zoom = wider ? out : zoomIn;
      camera = {
        x: camera.x + (goal.x - camera.x) * move,
        y: camera.y + (goal.y - camera.y) * move,
        half: Math.exp(
          Math.log(camera.half) + (Math.log(goal.half) - Math.log(camera.half)) * zoom,
        ),
      };
    }
    samples.push(camera);
  }
  return samples;
}

interface Clock {
  intro: number;
  slot: number;
  raceS: number;
  /** The races shown as races. */
  shown: ReadonlySet<RecapItem>;
  draw: (length: number, race: boolean) => number;
  /** How long the video is, given when the last beat ends. */
  duration: (end: number) => number;
}

/** As long as the year needs. */
function autoClock(items: readonly RecapItem[]): Clock {
  const raceCount = items.filter((i) => i.race).length;
  const raceS = raceCount ? Math.min(RACE_S, RACES_MAX_S / raceCount) : 0;
  const ordinary = items.length - raceCount;
  const slot = ordinary
    ? Math.min(
        SLOT_MAX_S,
        Math.max(Math.min(SLOT_EASY_S, ORDINARY_MAX_S / ordinary), ORDINARY_S / ordinary),
      )
    : 0;
  return {
    intro: INTRO_S,
    slot,
    raceS: Math.max(raceS, slot),
    shown: new Set(items.filter((i) => i.race)),
    draw: (length, race) => Math.min(DRAW_MAX_S, race ? length * 0.75 : length),
    duration: (end) => Math.max(SHORTEST_S, Math.ceil(end + FINALE_S)),
  };
}

/** The year in exactly the seconds chosen. */
function chosenClock(items: readonly RecapItem[], length: ChosenSeconds): Clock {
  const intro = grown(length, 0.5, 1);
  const room = length - intro - grown(length, 2.8, 5.5);
  const n = Math.max(items.length, 1);
  const forRaces = spare(room, n, RACES_SHARE);
  const races = items.filter((i) => i.race).sort((a, b) => b.distanceM - a.distanceM);
  // Every race if there is time to read them all, or else the longest ones.
  const shown =
    room / n >= RACE_READ_S ? races : races.slice(0, Math.floor(forRaces / RACE_READ_S));
  const ordinary = n - shown.length;
  const share = Math.max(
    // Half as long again as the rest in a quiet year...
    (1.5 * room) / (ordinary + 1.5 * shown.length),
    // ...or, in a busy one, a moment to read it, longer in a longer video.
    shown.length
      ? Math.min(grown(length, 1.2, 3), Math.max(RACE_READ_S, forRaces / shown.length))
      : 0,
  );
  const raceS = Math.min(SLOT_CEILING_S * 1.5, share);
  const slot = ordinary
    ? Math.min(SLOT_CEILING_S, (room - raceS * shown.length) / ordinary)
    : raceS;
  return {
    intro,
    slot,
    raceS,
    shown: new Set(shown),
    draw: (s, race) => drawFor(race ? s * 0.75 : s),
    duration: () => length,
  };
}

/** The model's timeline at a length, worked out once. */
export const timelineOf = perLength((model: RecapModel, length): Timeline => {
  const items = model.items;
  const clock = length === "auto" ? autoClock(items) : chosenClock(items, length);
  let at = clock.intro;
  let races = 0;
  const beats = items.map((item): Beat => {
    const shown = clock.shown.has(item);
    const seconds = shown ? clock.raceS : clock.slot;
    // Numbered among all the year's races, whether or not each is shown as one.
    if (item.race) races += 1;
    const beat = {
      item,
      from: at,
      to: at + seconds,
      draw: clock.draw(seconds, shown),
      race: shown ? races : 0,
    };
    at += seconds;
    return beat;
  });
  const finaleFrom = at;
  const partial = {
    beats,
    placed: items.map(place),
    races,
    duration: clock.duration(finaleFrom),
    slot: clock.slot,
    finaleFrom,
    home: homeOf(items),
  };
  return { ...partial, cameras: cameraPath(partial) };
});

/** The camera at `t`, between two samples. */
export function cameraAt(timeline: Timeline, t: number): Camera {
  const f = Math.max(0, t) * CAMERA_RATE;
  const i = Math.min(timeline.cameras.length - 1, Math.floor(f));
  const a = timeline.cameras[i] ?? { x: 0, y: 0, half: VIEW_MIN_M };
  const b = timeline.cameras[i + 1] ?? a;
  const u = f - Math.floor(f);
  // Across a cut the two samples are worlds apart: no blend, but the side of the same beat.
  if (isCut(a, b, 0.5)) return beatAt(timeline, t) === beatAt(timeline, i / CAMERA_RATE) ? a : b;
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
