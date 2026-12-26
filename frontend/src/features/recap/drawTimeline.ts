// The "timeline" style: the year one activity at a time, at its real place. A date and a
// running total up top, the route of the moment bright on the faint routes before it, and
// where it was underneath; races get the screen to themselves for a moment.
import {
  activityNoun,
  drawContours,
  drawFooter,
  drawStripe,
  font,
  footerBase,
  measureFooter,
  MONTHS,
  RECAP_SIZES,
  SIDE,
  type Colors,
  type RecapSize,
} from "@/features/recap/canvasKit";
import type { RecapLength } from "@/features/recap/pacing";
import type { Point, RecapModel } from "@/features/recap/recapModel";
import {
  beatAt,
  cameraAt,
  drawn,
  timelineOf,
  timelineTotals,
  type Placed,
} from "@/features/recap/timeline";
import { distanceUnit, distanceValue, formatDistance, formatDuration } from "@/lib/format";

/** Routes done this long ago have faded to their resting brightness. */
const FADE_S = 1.6;
const RESTING_ALPHA = 0.38;

const whole = (metres: number) => Math.round(distanceValue(metres)).toLocaleString("en-US");

/** "2026-01-05" as "05 JAN". */
const dayLabel = (day: string) =>
  `${day.slice(8, 10)} ${MONTHS[Number(day.slice(5, 7)) - 1] ?? ""}`.trim();

/** Strokes a placed route's first `part`, through `at`, and returns where the pen is. */
function stroke(
  ctx: CanvasRenderingContext2D,
  route: Placed,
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

/** Text that fits `room` across, shrunk from `px` until it does. */
function fitted(
  ctx: CanvasRenderingContext2D,
  text: string,
  weight: number,
  px: number,
  room: number,
) {
  let size = px;
  ctx.font = font(weight, size);
  while (size > 40 && ctx.measureText(text).width > room) {
    size -= 4;
    ctx.font = font(weight, size);
  }
  return size;
}

/** A number in ink and its word in a quieter colour after it, anchored by `align`. */
function figure(
  ctx: CanvasRenderingContext2D,
  value: string,
  word: string,
  x: number,
  y: number,
  align: "left" | "center" | "right",
  colors: Colors,
) {
  ctx.font = font(900, 44);
  const valueW = ctx.measureText(value).width;
  ctx.font = font(700, 34);
  const wordW = ctx.measureText(` ${word}`).width;
  const left =
    align === "left" ? x : align === "right" ? x - valueW - wordW : x - (valueW + wordW) / 2;
  ctx.textAlign = "left";
  ctx.font = font(900, 44);
  ctx.fillStyle = colors.ink;
  ctx.fillText(value, left, y);
  ctx.font = font(700, 34);
  ctx.fillStyle = colors.muted;
  ctx.fillText(` ${word}`, left + valueW, y);
}

export function drawTimeline(
  ctx: CanvasRenderingContext2D,
  model: RecapModel,
  size: RecapSize,
  colors: Colors,
  t: number,
  length?: RecapLength,
) {
  const timeline = timelineOf(model, length);
  const { width, height } = RECAP_SIZES[size];
  const story = size === "story";
  const headTop = story ? 120 : 48;
  const base = footerBase(size);
  const footer = measureFooter(ctx, width, base);
  const bottomTop = footer.ruleY - 200;
  const mapTop = headTop + 400;
  const map = { x: 0, y: mapTop, w: width, h: bottomTop - mapTop };
  const index = beatAt(timeline, t);
  const finale = t >= timeline.finaleFrom;
  const beat = index >= 0 && !finale ? timeline.beats[index] : undefined;

  ctx.save();
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.fillStyle = colors.page;
  ctx.fillRect(0, 0, width, height);
  drawContours(ctx, width, height, colors);

  // The map: every route so far where it really is, the one of the moment bright.
  const camera = cameraAt(timeline, t);
  const scale = Math.min(map.w, map.h) / 2 / camera.half;
  const cx = map.x + map.w / 2;
  const cy = map.y + map.h / 2;
  const at = ([x, y]: Point): Point => [cx + (x - camera.x) * scale, cy + (y - camera.y) * scale];
  const seen = (r: Placed) =>
    Math.abs(r.x - camera.x) - r.half < (map.w / 2 / scale) * 1.1 &&
    Math.abs(r.y - camera.y) - r.half < (map.h / 2 / scale) * 1.1;
  ctx.save();
  ctx.beginPath();
  ctx.rect(map.x, map.y, map.w, map.h);
  ctx.clip();
  const last = finale ? timeline.beats.length - 1 : index;
  for (let i = 0; i <= last; i++) {
    const route = timeline.placed[i];
    const b = timeline.beats[i];
    if (!route || !b || (i === index && !finale)) continue;
    if (!seen(route)) continue;
    const age = (t - b.to) / FADE_S;
    ctx.globalAlpha = finale
      ? 0.55
      : RESTING_ALPHA + (1 - RESTING_ALPHA) * 0.6 * Math.max(0, 1 - age);
    ctx.strokeStyle = colors[b.item.kind];
    ctx.lineWidth = 3;
    stroke(ctx, route, at);
  }
  ctx.globalAlpha = 1;
  const route = beat ? timeline.placed[index] : null;
  if (beat && route) {
    const part = drawn(beat, t);
    const eased = part * part * (3 - 2 * part);
    ctx.strokeStyle = colors[beat.item.kind];
    // The whole route, faint, under the line being drawn: a short one is never a lone dot.
    ctx.globalAlpha = 0.3;
    ctx.lineWidth = 4;
    stroke(ctx, route, at);
    ctx.globalAlpha = 0.22;
    ctx.lineWidth = 22;
    stroke(ctx, route, at, eased);
    ctx.globalAlpha = 1;
    ctx.lineWidth = 7;
    const pen = stroke(ctx, route, at, eased);
    if (pen) {
      ctx.fillStyle = colors.ink;
      ctx.beginPath();
      ctx.arc(pen[0], pen[1], 11, 0, Math.PI * 2);
      ctx.fill();
    }
  } else if (index < 0) {
    // Before the first: a dot where the year begins, breathing.
    ctx.strokeStyle = colors.ink;
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.arc(cx, cy, 14 + 4 * Math.sin(t * 6), 0, Math.PI * 2);
    ctx.stroke();
  }
  ctx.restore();
  // The map fades into the page above and below.
  for (const [y0, y1] of [
    [map.y, map.y + 70],
    [map.y + map.h, map.y + map.h - 70],
  ] as const) {
    const fade = ctx.createLinearGradient(0, y0, 0, y1);
    fade.addColorStop(0, colors.page);
    fade.addColorStop(1, `${colors.page}00`);
    ctx.fillStyle = fade;
    ctx.fillRect(0, Math.min(y0, y1), width, 70);
  }

  // The head: year and day, the distance so far, and what it is made of.
  const totals = timelineTotals(timeline, t);
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  ctx.fillStyle = colors.ink;
  ctx.font = font(700, 46);
  ctx.fillText(String(model.year), SIDE, headTop + 50);
  ctx.textAlign = "right";
  ctx.fillStyle = beat?.race ? colors.stripe : colors.ink;
  const first = timeline.beats[0]?.item.day ?? `${model.year}-01-01`;
  ctx.fillText(
    finale ? `JAN – ${MONTHS[model.lastMonth] ?? "DEC"}` : dayLabel(beat?.item.day ?? first),
    width - SIDE,
    headTop + 50,
  );
  ctx.textAlign = "left";
  ctx.fillStyle = colors.ink;
  ctx.font = font(900, 250);
  const number = whole(totals.distanceM);
  ctx.fillText(number, SIDE - 8, headTop + 280);
  const unitX = SIDE - 8 + ctx.measureText(number).width + 14;
  ctx.font = font(900, 80);
  ctx.fillStyle = colors.run;
  ctx.fillText(distanceUnit().toUpperCase(), unitX, headTop + 280);
  const hours = Math.round(totals.movingS / 3600);
  figure(
    ctx,
    String(totals.count),
    activityNoun(model.kinds, totals.count),
    SIDE,
    headTop + 345,
    "left",
    colors,
  );
  figure(
    ctx,
    String(hours),
    hours === 1 ? "HOUR" : "HOURS",
    width / 2,
    headTop + 345,
    "center",
    colors,
  );
  if (model.placed)
    figure(
      ctx,
      String(totals.places),
      totals.places === 1 ? "CITY" : "CITIES",
      width - SIDE,
      headTop + 345,
      "right",
      colors,
    );
  ctx.fillStyle = colors.faint;
  ctx.fillRect(SIDE, headTop + 378, width - 2 * SIDE, 3);
  drawStripe(ctx, SIDE, headTop + 373, colors);

  // The foot: where it was, or the race's name, or where the year was spent.
  ctx.textAlign = "left";
  const room = width - 2 * SIDE;
  if (finale) {
    const home = timeline.home;
    ctx.fillStyle = colors.muted;
    ctx.font = font(700, 36);
    ctx.fillText(home ? "MOST OFTEN IN" : "THE YEAR", SIDE, bottomTop + 50);
    const name = (
      home?.name ?? `${model.items.length} ${activityNoun(model.kinds, 2)}`
    ).toUpperCase();
    ctx.fillStyle = colors.ink;
    const px = fitted(ctx, name, 900, 110, room);
    ctx.font = font(900, px);
    ctx.fillText(name, SIDE - 4, bottomTop + 150);
    if (home) {
      ctx.fillStyle = colors.stripe;
      ctx.font = font(700, 40);
      ctx.fillText(
        `${home.count} ${activityNoun(model.kinds, home.count)}  ·  ${formatDistance(home.distanceM).toUpperCase()}`,
        SIDE,
        bottomTop + 200,
      );
    }
  } else if (beat?.race) {
    const name = (beat.item.name || "RACE").toUpperCase();
    ctx.fillStyle = colors.ink;
    const px = fitted(ctx, name, 900, 110, room);
    ctx.font = font(900, px);
    ctx.fillText(name, SIDE - 4, bottomTop + 130);
    ctx.fillStyle = colors.stripe;
    ctx.font = font(700, 40);
    const parts = [
      formatDistance(beat.item.distanceM).toUpperCase(),
      beat.item.movingS > 0 ? formatDuration(beat.item.movingS) : null,
      timeline.races > 1 ? `RACE ${beat.race} OF ${timeline.races}` : null,
    ].filter(Boolean);
    ctx.fillText(parts.join("  ·  "), SIDE, bottomTop + 190);
  } else if (beat) {
    const where = beat.item.shape
      ? (beat.item.place?.name ?? (model.placed ? "OUT THERE" : "")).toUpperCase()
      : "INDOORS";
    ctx.font = font(900, 64);
    ctx.fillStyle = colors.ink;
    const px = fitted(ctx, where, 900, 64, room - 260);
    ctx.font = font(900, px);
    ctx.fillText(where, SIDE, bottomTop + 170);
    ctx.textAlign = "right";
    ctx.fillStyle = colors[beat.item.kind];
    ctx.font = font(900, 64);
    ctx.fillText(formatDistance(beat.item.distanceM).toUpperCase(), width - SIDE, bottomTop + 170);
  }

  drawFooter(ctx, footer, base, width, colors);
  ctx.restore();
}
