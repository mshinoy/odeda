// The "dial" style: the year place by place in a round map, ringed by the months with a tick
// for every day something was done. Under it the year's distance and a table by sport; between
// places a globe turns; at the close, the biggest event of the year.
import {
  activityNoun,
  drawContours,
  drawFooter,
  font,
  footerBase,
  KIND_LABEL,
  measureFooter,
  MONTHS,
  RECAP_SIZES,
  SIDE,
  type Colors,
  type RecapSize,
} from "@/features/recap/canvasKit";
import {
  dialBeatAt,
  dialOf,
  CLOSE_MIN_M,
  dialTotals,
  frame,
  type Dial,
  type DialRoute,
} from "@/features/recap/dial";
import { MAP_CREDIT, tileFor, type Tile } from "@/features/recap/dialTiles";
import { loadedLand } from "@/features/recap/places/land";
import type { RecapLength } from "@/features/recap/pacing";
import { RECAP_KINDS, type Point, type RecapModel } from "@/features/recap/recapModel";
import {
  distanceUnit,
  distanceValue,
  formatDistance,
  formatDuration,
  formatElevation,
} from "@/lib/format";

const toRad = Math.PI / 180;
const whole = (metres: number) => Math.round(distanceValue(metres)).toLocaleString("en-US");
const ease = (u: number) => u * u * (3 - 2 * u);
const clamp = (u: number) => Math.max(0, Math.min(1, u));

/** The sports picked, as words: "RUNS & RIDES". */
function sportsLabel(model: RecapModel) {
  const words = RECAP_KINDS.filter((kind) => model.kinds.includes(kind)).map((kind) =>
    activityNoun([kind], 2),
  );
  return words.length > 1 ? `${words.slice(0, -1).join(", ")} & ${words.at(-1)}` : (words[0] ?? "");
}

/** "12H 41M", for a total that runs into days. */
const hoursMinutes = (seconds: number) =>
  `${Math.floor(seconds / 3600)}H ${String(Math.floor((seconds % 3600) / 60)).padStart(2, "0")}M`;

/** Day of the year, 0 for 1 January. */
const dayOfYear = (day: string) =>
  (Date.UTC(Number(day.slice(0, 4)), Number(day.slice(5, 7)) - 1, Number(day.slice(8, 10))) -
    Date.UTC(Number(day.slice(0, 4)), 0, 1)) /
  86_400_000;

const dayLabel = (day: string) =>
  `${day.slice(8, 10)} ${MONTHS[Number(day.slice(5, 7)) - 1] ?? ""}`.trim();

interface Disc {
  cx: number;
  cy: number;
  r: number;
}

/** Strokes a route's first `part` through `at`, and returns where the pen is. */
function stroke(
  ctx: CanvasRenderingContext2D,
  route: DialRoute,
  at: (p: Point) => Point,
  part = 1,
): Point | null {
  let total = 0;
  for (const piece of route.pieces)
    for (let i = 1; i < piece.length; i++) {
      const [a, b] = [piece[i - 1], piece[i]];
      if (a && b) total += Math.hypot(b[0] - a[0], b[1] - a[1]);
    }
  let left = total * part;
  let pen: Point | null = null;
  ctx.beginPath();
  for (const piece of route.pieces) {
    if (left <= 0) break;
    let previous: Point | null = null;
    for (const p of piece) {
      if (!previous) {
        pen = at(p);
        ctx.moveTo(pen[0], pen[1]);
      } else {
        const length = Math.hypot(p[0] - previous[0], p[1] - previous[1]);
        const u = length > 0 ? Math.min(1, left / length) : 1;
        pen = at([previous[0] + (p[0] - previous[0]) * u, previous[1] + (p[1] - previous[1]) * u]);
        ctx.lineTo(pen[0], pen[1]);
        left -= length;
        if (u < 1) break;
      }
      previous = p;
    }
  }
  ctx.stroke();
  return pen;
}

/** The disc's ground: a real map if there is one, otherwise contour lines and rings. */
function drawGround(
  ctx: CanvasRenderingContext2D,
  disc: Disc,
  view: { x: number; y: number; half: number },
  tiles: readonly Tile[] | undefined,
  colors: Colors,
) {
  const tile = tileFor(tiles, view);
  ctx.fillStyle = colors.disc;
  ctx.fillRect(disc.cx - disc.r, disc.cy - disc.r, disc.r * 2, disc.r * 2);
  if (tile) {
    const scale = disc.r / view.half;
    const size = tile.half * 2 * scale;
    ctx.drawImage(
      tile.image,
      disc.cx + (tile.x - tile.half - view.x) * scale,
      disc.cy + (tile.y - tile.half - view.y) * scale,
      size,
      size,
    );
    // Dimmed, so the routes stay the brightest thing.
    ctx.globalAlpha = 0.35;
    ctx.fillStyle = colors.page;
    ctx.fillRect(disc.cx - disc.r, disc.cy - disc.r, disc.r * 2, disc.r * 2);
    ctx.globalAlpha = 1;
    return;
  }
  ctx.save();
  ctx.translate(disc.cx - disc.r, disc.cy - disc.r);
  drawContours(ctx, disc.r * 2, disc.r * 2, colors);
  ctx.restore();
  ctx.strokeStyle = colors.contour;
  ctx.lineWidth = 1.5;
  for (const f of [0.33, 0.66]) {
    ctx.beginPath();
    ctx.arc(disc.cx, disc.cy, disc.r * f, 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.beginPath();
  ctx.moveTo(disc.cx - disc.r, disc.cy);
  ctx.lineTo(disc.cx + disc.r, disc.cy);
  ctx.moveTo(disc.cx, disc.cy - disc.r);
  ctx.lineTo(disc.cx, disc.cy + disc.r);
  ctx.stroke();
}

/** One place's routes so far, the latest bright. */
function drawPlace(
  ctx: CanvasRenderingContext2D,
  dial: Dial,
  disc: Disc,
  place: number,
  upTo: number,
  part: number,
  tiles: Tile[][] | undefined,
  colors: Colors,
  model: RecapModel,
) {
  if (!dial.places[place]) return;
  // The view grows with the place's routes: the latest included as it is drawn.
  let previous: { x: number; y: number; half: number } | null = null;
  for (let i = upTo - 1; i >= 0 && !previous; i--)
    if (dial.placeOf[i] === place) previous = dial.views[i] ?? null;
  const next = dial.placeOf[upTo] === place ? (dial.views[upTo] ?? previous) : previous;
  const into = previous ?? next;
  if (!into || !next) return;
  const u = ease(clamp(part * 1.5));
  const view = {
    x: into.x + (next.x - into.x) * u,
    y: into.y + (next.y - into.y) * u,
    half: Math.exp(Math.log(into.half) + (Math.log(next.half) - Math.log(into.half)) * u),
  };
  drawGround(ctx, disc, view, tiles?.[place], colors);
  const scale = disc.r / view.half;
  const at = ([x, y]: Point): Point => [
    disc.cx + (x - view.x) * scale,
    disc.cy + (y - view.y) * scale,
  ];
  ctx.lineWidth = 3;
  for (let i = 0; i < upTo; i++) {
    const route = dial.routes[i];
    const item = model.items[i];
    if (!route || !item || dial.placeOf[i] !== place) continue;
    ctx.globalAlpha = 0.5;
    ctx.strokeStyle = colors[item.kind];
    stroke(ctx, route, at);
  }
  ctx.globalAlpha = 1;
  const route = dial.routes[upTo];
  const item = model.items[upTo];
  if (!route || !item || dial.placeOf[upTo] !== place) return;
  ctx.strokeStyle = colors[item.kind];
  ctx.globalAlpha = 0.25;
  ctx.lineWidth = 18;
  stroke(ctx, route, at, ease(part));
  ctx.globalAlpha = 1;
  ctx.lineWidth = 6;
  const pen = stroke(ctx, route, at, ease(part));
  if (pen) {
    ctx.fillStyle = colors.ink;
    ctx.beginPath();
    ctx.arc(pen[0], pen[1], 9, 0, Math.PI * 2);
    ctx.fill();
  }
}

/** A globe turning from one place to the next, with the way between drawn as an arc. */
function drawGlobe(
  ctx: CanvasRenderingContext2D,
  disc: Disc,
  from: Point,
  to: Point,
  u: number,
  colors: Colors,
) {
  const centre: Point = [
    from[0] + (to[0] - from[0]) * ease(u),
    from[1] + (((to[1] - from[1] + 540) % 360) - 180) * ease(u),
  ];
  const [lat0, lon0] = [centre[0] * toRad, centre[1] * toRad];
  // Close enough that the way between spans a good part of the disc, however short it is.
  const apart = Math.acos(
    Math.max(
      -1,
      Math.min(
        1,
        Math.sin(from[0] * toRad) * Math.sin(to[0] * toRad) +
          Math.cos(from[0] * toRad) * Math.cos(to[0] * toRad) * Math.cos((to[1] - from[1]) * toRad),
      ),
    ),
  );
  const zoom = Math.max(1, Math.min(400, 0.9 / Math.max(apart, 1e-4)));
  const r = disc.r * 0.92 * zoom;
  // Lines a sensible distance apart at that closeness.
  const step = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20].find((d) => d * toRad * r >= disc.r * 0.25) ?? 20;
  const project = ([lat, lon]: Point): Point | null => {
    const [p, l] = [lat * toRad, lon * toRad];
    const cosc = Math.sin(lat0) * Math.sin(p) + Math.cos(lat0) * Math.cos(p) * Math.cos(l - lon0);
    if (cosc < 0) return null;
    return [
      disc.cx + r * Math.cos(p) * Math.sin(l - lon0),
      disc.cy -
        r * (Math.cos(lat0) * Math.sin(p) - Math.sin(lat0) * Math.cos(p) * Math.cos(l - lon0)),
    ];
  };
  const line = (points: Point[]) => {
    ctx.beginPath();
    let drawing = false;
    for (const point of points) {
      const xy = project(point);
      if (!xy) {
        drawing = false;
        continue;
      }
      if (drawing) ctx.lineTo(xy[0], xy[1]);
      else ctx.moveTo(xy[0], xy[1]);
      drawing = true;
    }
    ctx.stroke();
  };
  ctx.fillStyle = colors.disc;
  ctx.beginPath();
  ctx.arc(disc.cx, disc.cy, r, 0, Math.PI * 2);
  ctx.fill();
  ctx.strokeStyle = colors.contour;
  ctx.lineWidth = 1.5;
  // Only the lines near the middle when close in; all of them on the whole globe.
  const span = Math.min(180, (2.2 * disc.r) / r / toRad);
  const lineStep = Math.max(span / 36, 0.01);
  const near = (v: number, c: number, wrap: number) =>
    Math.abs(((v - c + wrap * 1.5) % wrap) - wrap / 2) <= span;
  for (let lon = -180; lon < 180; lon += step) {
    if (!near(lon, centre[1], 360)) continue;
    const lats = Array.from({ length: 73 }, (_, i) => centre[0] - span + (i * 2 * span) / 72);
    line(lats.filter((lat) => lat >= -90 && lat <= 90).map((lat): Point => [lat, lon]));
  }
  for (let lat = -90 + step; lat < 90; lat += step) {
    if (Math.abs(lat - centre[0]) > span) continue;
    const count = Math.ceil((2 * span) / lineStep);
    line(
      Array.from({ length: count + 1 }, (_, i): Point => [lat, centre[1] - span + i * lineStep]),
    );
  }
  // The land, filled where a whole ring faces us, outlined where it turns away.
  const land = loadedLand();
  if (land) {
    ctx.lineWidth = 2;
    for (const ring of land) {
      const xy = ring.map(project);
      if (xy.every((p) => p !== null)) {
        ctx.beginPath();
        xy.forEach((p, i) => (i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1])));
        ctx.closePath();
        ctx.fillStyle = colors.faint;
        ctx.globalAlpha = 0.55;
        ctx.fill();
        ctx.globalAlpha = 1;
        ctx.strokeStyle = colors.muted;
        ctx.stroke();
      } else if (xy.some((p) => p !== null)) {
        ctx.strokeStyle = colors.muted;
        line(ring);
      }
    }
  }
  ctx.strokeStyle = colors.faint;
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.arc(disc.cx, disc.cy, r, 0, Math.PI * 2);
  ctx.stroke();
  // The way between, along the great circle, drawn as the globe turns.
  const [a, b] = [from, to].map(([lat, lon]) => [
    Math.cos(lat * toRad) * Math.cos(lon * toRad),
    Math.cos(lat * toRad) * Math.sin(lon * toRad),
    Math.sin(lat * toRad),
  ]) as [number[], number[]];
  const angle = Math.acos(
    Math.max(
      -1,
      Math.min(
        1,
        a.reduce((sum, v, i) => sum + v * (b[i] ?? 0), 0),
      ),
    ),
  );
  const along = (f: number): Point => {
    if (angle < 1e-6) return from;
    const [s, k] = [Math.sin((1 - f) * angle), Math.sin(f * angle)];
    const v = a.map((x, i) => (s * x + k * (b[i] ?? 0)) / Math.sin(angle));
    const [x = 0, y = 0, z = 0] = v;
    return [Math.atan2(z, Math.hypot(x, y)) / toRad, Math.atan2(y, x) / toRad];
  };
  const reach = clamp((u - 0.15) / 0.7);
  ctx.strokeStyle = colors.stripe;
  ctx.lineWidth = 5;
  line(Array.from({ length: 41 }, (_, i) => along((i / 40) * reach)));
  for (const [point, shown] of [
    [from, true],
    [to, reach >= 1],
  ] as const) {
    const xy = project(point);
    if (!xy || !shown) continue;
    ctx.fillStyle = colors.ink;
    ctx.beginPath();
    ctx.arc(xy[0], xy[1], 9, 0, Math.PI * 2);
    ctx.fill();
  }
}

/** The months round the disc and a tick for every day, longer and coloured where done. */
function drawRing(
  ctx: CanvasRenderingContext2D,
  disc: Disc,
  model: RecapModel,
  days: Map<string, keyof typeof KIND_LABEL>,
  today: string | null,
  colors: Colors,
) {
  const daysInYear = (Date.UTC(model.year + 1, 0, 1) - Date.UTC(model.year, 0, 1)) / 86_400_000;
  const angle = (d: number) => -Math.PI / 2 + (2 * Math.PI * d) / daysInYear;
  const inner = disc.r + 14;
  const tick = (d: number, length: number, width: number, color: string) => {
    const a = angle(d + 0.5);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(disc.cx + Math.cos(a) * inner, disc.cy + Math.sin(a) * inner);
    ctx.lineTo(disc.cx + Math.cos(a) * (inner + length), disc.cy + Math.sin(a) * (inner + length));
    ctx.stroke();
  };
  ctx.lineCap = "butt";
  for (let d = 0; d < daysInYear; d++) tick(d, 7, 2, colors.faint);
  for (const [day, kind] of days) tick(dayOfYear(day), 22, 4, colors[kind]);
  if (today) tick(dayOfYear(today), 40, 6, colors.stripe);
  ctx.lineCap = "round";
  ctx.font = font(700, 28);
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillStyle = colors.muted;
  MONTHS.forEach((name, m) => {
    const middle = dayOfYear(`${model.year}-${String(m + 1).padStart(2, "0")}-15`);
    const a = angle(middle);
    const r = inner + 62;
    ctx.fillText(name, disc.cx + Math.cos(a) * r, disc.cy + Math.sin(a) * r);
  });
  ctx.textBaseline = "alphabetic";
}

export function drawDial(
  ctx: CanvasRenderingContext2D,
  model: RecapModel,
  size: RecapSize,
  colors: Colors,
  t: number,
  tiles: Tile[][] | undefined,
  length?: RecapLength,
) {
  const dial = dialOf(model, length);
  // The close draws its route and counts up at the start, then holds; quicker in a short video.
  const closeS = Math.min(2.5, (dial.duration - dial.finaleFrom) * 0.56);
  const { width, height } = RECAP_SIZES[size];
  const story = size === "story";
  const headTop = story ? 120 : 48;
  const base = footerBase(size);
  const footer = measureFooter(ctx, width, base);
  const bottomH = story ? 450 : 420;
  const top = headTop + 90;
  const room = footer.ruleY - bottomH - top;
  const r = Math.min(width / 2 - 100, (room - 170) / 2);
  const disc = { cx: width / 2, cy: top + 85 + r, r };
  const index = dialBeatAt(dial, t);
  const beat = dial.beats[index];
  const finale = t >= dial.finaleFrom;
  const totals = dialTotals(dial, finale ? Infinity : t);

  ctx.save();
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.fillStyle = colors.page;
  ctx.fillRect(0, 0, width, height);
  drawContours(ctx, width, height, colors);

  // The disc.
  ctx.save();
  ctx.beginPath();
  ctx.arc(disc.cx, disc.cy, disc.r, 0, Math.PI * 2);
  ctx.clip();
  let place: number;
  const biggest = dial.biggest;
  if (finale && biggest !== null) {
    const route = dial.routes[biggest];
    const item = model.items[biggest];
    place = dial.placeOf[biggest] ?? -1;
    const view = route ? frame([route], CLOSE_MIN_M / 2) : null;
    if (view && route && item) {
      drawGround(ctx, disc, view, tiles?.[place], colors);
      const scale = disc.r / view.half;
      const at = ([x, y]: Point): Point => [
        disc.cx + (x - view.x) * scale,
        disc.cy + (y - view.y) * scale,
      ];
      const part = ease(clamp((t - dial.finaleFrom) / closeS));
      ctx.strokeStyle = colors[item.kind];
      ctx.globalAlpha = 0.25;
      ctx.lineWidth = 30;
      stroke(ctx, route, at, part);
      ctx.globalAlpha = 1;
      ctx.lineWidth = 9;
      stroke(ctx, route, at, part);
    } else {
      ctx.fillStyle = colors.disc;
      ctx.fillRect(disc.cx - disc.r, disc.cy - disc.r, disc.r * 2, disc.r * 2);
    }
  } else if (beat?.kind === "move") {
    const u = clamp((t - beat.from) / (beat.to - beat.from));
    const [a, b] = [dial.places[beat.fromPlace], dial.places[beat.toPlace]];
    place = beat.toPlace;
    if (a && b) drawGlobe(ctx, disc, a.centre, b.centre, u, colors);
  } else if (beat?.kind === "item" && beat.place >= 0) {
    place = beat.place;
    const upTo = model.items.indexOf(beat.item);
    const part = beat.draw > 0 ? clamp((t - beat.from) / beat.draw) : 1;
    drawPlace(ctx, dial, disc, place, upTo, part, tiles, colors, model);
  } else {
    // Before the first route: the first place waiting, or an empty disc.
    const first = dial.placeOf.find((p) => p >= 0) ?? -1;
    if (first >= 0) drawPlace(ctx, dial, disc, first, 0, 0, tiles, colors, model);
    else {
      ctx.fillStyle = colors.disc;
      ctx.fillRect(disc.cx - disc.r, disc.cy - disc.r, disc.r * 2, disc.r * 2);
    }
    place = first;
  }
  ctx.restore();
  drawRing(ctx, disc, model, totals.days, finale ? null : totals.today, colors);

  // The head: where, and how many routes there so far.
  const here = dial.places[place];
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  const moving = !finale && beat?.kind === "move";
  const name = `${moving ? "→ " : ""}${here?.name || (place < 0 ? "INDOORS" : "")}`.toUpperCase();
  ctx.fillStyle = colors.ink;
  ctx.font = font(900, 64);
  ctx.fillText(name, SIDE, headTop + 50);
  const nameW = ctx.measureText(name).width;
  if (here?.country && here.country.toUpperCase() !== name) {
    ctx.fillStyle = colors.muted;
    ctx.font = font(700, 36);
    ctx.fillText(`, ${here.country.toUpperCase()}`, SIDE + nameW + 4, headTop + 50);
  }
  ctx.textAlign = "right";
  if (place >= 0 && !moving) {
    const routes = totals.routesAt[place] ?? 0;
    ctx.fillStyle = colors.ink;
    ctx.font = font(900, 44);
    ctx.fillText(String(routes), width - SIDE, headTop + 40);
    ctx.fillStyle = colors.muted;
    ctx.font = font(700, 28);
    ctx.fillText(routes === 1 ? "ROUTE" : "ROUTES", width - SIDE, headTop + 72);
  }

  // The foot: the year so far and its table, or at the close the biggest event.
  const y0 = footer.ruleY - bottomH;
  if (tiles?.some((t) => t.length > 0)) {
    ctx.textAlign = "right";
    ctx.fillStyle = colors.muted;
    ctx.font = font(600, 22);
    ctx.fillText(MAP_CREDIT, width - SIDE, y0 + 36);
  }
  ctx.textAlign = "left";
  const big = biggest !== null ? model.items[biggest] : undefined;
  if (finale && big) {
    const u = ease(clamp((t - dial.finaleFrom) / (0.8 * closeS)));
    ctx.fillStyle = colors.muted;
    ctx.font = font(700, 34);
    ctx.fillText(
      `${dayLabel(big.day)}  ·  ${big.race ? "BIGGEST RACE" : `LONGEST ${KIND_LABEL[big.kind]}`}`,
      SIDE,
      y0 + 40,
    );
    const title = (big.name || `${here?.name ?? ""} ${KIND_LABEL[big.kind]}`).trim().toUpperCase();
    ctx.fillStyle = colors.run;
    let px = 84;
    ctx.font = font(900, px);
    while (px > 44 && ctx.measureText(title).width > width - 2 * SIDE) {
      px -= 4;
      ctx.font = font(900, px);
    }
    ctx.fillText(title, SIDE, y0 + 120);
    ctx.fillStyle = colors.ink;
    ctx.font = font(900, 190);
    const value = distanceValue(big.distanceM * u).toFixed(1);
    ctx.fillText(value, SIDE - 6, y0 + 300);
    const after = SIDE - 6 + ctx.measureText(value).width + 12;
    ctx.font = font(900, 70);
    ctx.fillStyle = colors.run;
    ctx.fillText(distanceUnit().toUpperCase(), after, y0 + 300);
    ctx.fillStyle = colors.ink;
    ctx.font = font(900, 56);
    const time = big.movingS > 0 ? formatDuration(big.movingS * u) : "";
    ctx.fillText(time, SIDE, y0 + 380);
    ctx.textAlign = "right";
    ctx.fillStyle = colors.muted;
    ctx.font = font(700, 40);
    ctx.fillText(
      `${formatElevation(big.elevationGainM * u).toUpperCase()} CLIMBED`,
      width - SIDE,
      y0 + 380,
    );
  } else {
    const last = beat?.kind === "item" ? beat.item : undefined;
    ctx.fillStyle = colors.muted;
    ctx.font = font(700, 32);
    ctx.fillText(
      last
        ? `›  ${dayLabel(last.day)}  ·  ${KIND_LABEL[last.kind]}  ·  ${formatDistance(last.distanceM).toUpperCase()}`
        : `›  ${model.year}`,
      SIDE,
      y0 + 36,
    );
    ctx.fillStyle = colors.run;
    ctx.font = font(900, 48);
    ctx.fillText(`${sportsLabel(model)} IN ${model.year}`, SIDE, y0 + 96);
    ctx.fillStyle = colors.ink;
    ctx.font = font(900, 180);
    const number = whole(totals.distanceM);
    ctx.fillText(number, SIDE - 6, y0 + 262);
    const after = SIDE - 6 + ctx.measureText(number).width + 12;
    ctx.font = font(900, 64);
    ctx.fillStyle = colors.run;
    ctx.fillText(distanceUnit().toUpperCase(), after, y0 + 262);
    // A line for each sport picked, and the totals beside them.
    const kinds = RECAP_KINDS.filter((kind) => model.kinds.includes(kind));
    const half = width / 2;
    kinds.forEach((kind, i) => {
      const y = y0 + 320 + i * 44;
      const row = totals.byKind[kind];
      ctx.fillStyle = colors[kind];
      ctx.fillRect(SIDE, y - 24, 8, 28);
      ctx.textAlign = "left";
      ctx.fillStyle = colors.ink;
      ctx.font = font(700, 32);
      ctx.fillText(KIND_LABEL[kind], SIDE + 22, y);
      ctx.fillStyle = colors.muted;
      ctx.fillText(`${row.count}×`, SIDE + 120, y);
      ctx.textAlign = "right";
      ctx.fillStyle = colors.ink;
      ctx.fillText(formatDistance(row.distanceM).toUpperCase(), half - 30, y);
    });
    const stats: [string, string][] = [
      [activityNoun(model.kinds, totals.count), String(totals.count)],
      ["MOVING TIME", hoursMinutes(totals.movingS)],
      ["CLIMBED", formatElevation(totals.elevationGainM).toUpperCase()],
    ];
    stats.forEach(([label, value], i) => {
      const y = y0 + 320 + i * 44;
      ctx.textAlign = "left";
      ctx.fillStyle = colors.muted;
      ctx.font = font(700, 32);
      ctx.fillText(label, half + 20, y);
      ctx.textAlign = "right";
      ctx.fillStyle = colors.ink;
      ctx.fillText(value, width - SIDE, y);
    });
    ctx.fillStyle = colors.faint;
    ctx.fillRect(half, y0 + 292, 2, 44 * 3);
  }

  drawFooter(ctx, footer, base, width, colors);
  ctx.restore();
}
