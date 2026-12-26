// One frame of the recap on a canvas. The preview and the video both come from here, so what
// is on the page is what is saved.
import { recapColors, type Theme } from "@/design/tokens";
import {
  drawContours,
  drawFooter,
  drawStripe,
  font,
  footerBase,
  activityNoun,
  KIND_LABEL,
  measureFooter,
  MONTHS,
  RECAP_SIZES,
  SIDE,
  strokeActive,
  strokeShape,
  type Colors,
  type RecapSize,
  type Rect,
} from "@/features/recap/canvasKit";
import { dialOf } from "@/features/recap/dial";
import { tilesFor } from "@/features/recap/dialTiles";
import { drawDial } from "@/features/recap/drawDial";
import { drawTimeline } from "@/features/recap/drawTimeline";
import type { RecapLength } from "@/features/recap/pacing";
import { timelineOf } from "@/features/recap/timeline";
import {
  pacedLines,
  progress,
  RECAP_KINDS,
  totalsAt,
  type Point,
  type RecapModel,
  type Shape,
} from "@/features/recap/recapModel";
import { distanceUnit, distanceValue, formatDistance, formatElevation } from "@/lib/format";

export {
  footerBase,
  footerLayout,
  loadRecapFonts,
  RECAP_FONT,
  RECAP_SIZES,
  STORY_CLEAR,
  type RecapSize,
} from "@/features/recap/canvasKit";

export type RecapStyle = "months" | "glyph" | "stack" | "warp" | "timeline" | "dial";
export interface RecapLook {
  style: RecapStyle;
  size: RecapSize;
  theme: Theme;
  /** Real maps under the dial, when the viewer has turned them on. */
  maps?: boolean;
  /** How long the video is, in seconds; each style's own length when left out. */
  length?: RecapLength;
}

/** The styles that name places, and want the list of cities. */
export const PLACE_STYLES: readonly RecapStyle[] = ["timeline", "dial"];

/** How long a video is, in seconds: what was chosen, or else 15 for the line styles and as
 * long as the year needs for the timeline and the dial. */
export function recapDuration(
  model: RecapModel,
  { style, length }: Pick<RecapLook, "style" | "length">,
): number {
  if (style === "timeline") return timelineOf(model, length).duration;
  if (style === "dial") return dialOf(model, length).duration;
  return pacedLines(model, length).durationS;
}

/** How many routes the warp shows ahead of the camera, and behind it. */
const WARP_SEEN = 10;
const WARP_PASSED = 2.5;

/** How big a route is drawn next to the year's widest: shorter ones smaller, none tiny. */
const relativeSize = (shape: Shape, model: RecapModel) =>
  Math.max(0.62, (Math.max(shape.width, shape.height) / model.widestM) ** 0.18);

const placed =
  (cx: number, cy: number, scale: number) =>
  ([x, y]: Point): Point => [cx + x * scale, cy + y * scale];

function drawMonths(
  ctx: CanvasRenderingContext2D,
  model: RecapModel,
  t: number,
  area: Rect,
  colors: Colors,
) {
  const cw = area.w / 3;
  const ch = area.h / 4;
  const label = 46;
  const reached = Math.max(-1, ...model.items.filter((i) => t >= i.startS).map((i) => i.month));
  const active = new Set(
    model.items.filter((i) => progress(i, t) > 0 && progress(i, t) < 1).map((i) => i.month),
  );
  ctx.textAlign = "left";
  ctx.textBaseline = "top";
  ctx.font = font(900, 38);
  MONTHS.forEach((name, m) => {
    const x = area.x + (m % 3) * cw;
    const y = area.y + Math.floor(m / 3) * ch;
    ctx.fillStyle = m <= reached ? colors.ink : colors.faint;
    ctx.fillText(name, x, y);
    if (active.has(m)) ctx.fillRect(x, y + 42, 56, 6);
  });
  for (const item of model.drawn) {
    const f = progress(item, t);
    if (f <= 0) continue;
    const cx = area.x + (item.month % 3) * cw + cw / 2;
    const cy = area.y + Math.floor(item.month / 3) * ch + label + (ch - label) / 2;
    const scale =
      Math.min((cw * 0.82) / item.shape.width, ((ch - label) * 0.88) / item.shape.height) *
      relativeSize(item.shape, model);
    const at = placed(cx, cy, scale);
    if (f < 1) strokeActive(ctx, item.shape, at, f, colors[item.kind], 6, colors);
    else {
      ctx.strokeStyle = colors[item.kind];
      ctx.lineWidth = 3;
      strokeShape(ctx, item.shape, at, 1);
    }
  }
}

/** Every route the same small size, one after another like letters. */
function drawGlyph(
  ctx: CanvasRenderingContext2D,
  model: RecapModel,
  t: number,
  area: Rect,
  colors: Colors,
) {
  const n = model.drawn.length;
  if (n === 0) return;
  let columns = Math.max(1, Math.round(Math.sqrt((n * area.w) / area.h)));
  while (Math.ceil(n / columns) * (area.w / columns) > area.h) columns += 1;
  const cell = Math.min(area.w / columns, 180);
  const left = area.x + (area.w - cell * columns) / 2;
  const top = area.y + (area.h - cell * Math.ceil(n / columns)) / 2;
  model.drawn.forEach((item, i) => {
    const f = progress(item, t);
    if (f <= 0) return;
    const at = placed(
      left + (i % columns) * cell + cell / 2,
      top + Math.floor(i / columns) * cell + cell / 2,
      (cell * 0.74) / Math.max(item.shape.width, item.shape.height),
    );
    const width = Math.max(2.5, cell / 30);
    if (f < 1) strokeActive(ctx, item.shape, at, f, colors[item.kind], width * 1.5, colors);
    else {
      ctx.strokeStyle = colors[item.kind];
      ctx.lineWidth = width;
      strokeShape(ctx, item.shape, at, 1);
    }
  });
}

/** Every route the same reach, laid on one another into a ball of lines. */
function drawStack(
  ctx: CanvasRenderingContext2D,
  model: RecapModel,
  t: number,
  area: Rect,
  colors: Colors,
) {
  const cx = area.x + area.w / 2;
  const cy = area.y + area.h / 2;
  const reach = Math.min(area.w, area.h) / 2;
  for (const item of model.drawn) {
    const f = progress(item, t);
    if (f <= 0) continue;
    const at = placed(cx, cy, (reach * relativeSize(item.shape, model)) / item.shape.radius);
    if (f < 1) strokeActive(ctx, item.shape, at, f, colors[item.kind], 7, colors);
    else {
      // A route fades back once drawn, so the one being drawn stands out.
      const age = Math.min(1, (t - item.startS - item.drawS) / 1.5);
      ctx.strokeStyle = colors[item.kind];
      ctx.globalAlpha = 0.85 - 0.5 * age;
      ctx.lineWidth = 2.5;
      strokeShape(ctx, item.shape, at, 1);
      ctx.globalAlpha = 1;
    }
  }
}

/**
 * Flying into the middle of one route after another. The routes hang one behind the other;
 * the camera's place is which of them it has reached.
 */
export function warpCamera(model: RecapModel, t: number): number {
  const n = model.drawn.length;
  const first = model.drawn[0];
  const last = model.drawn[n - 1];
  if (!first || !last) return 0;
  const span = last.startS - first.startS;
  const flying = span > 0 ? ((t - first.startS - model.leadS) / span) * (n - 1) : 0;
  const end = last.startS + last.drawS;
  if (t <= end) return Math.min(n - 1, flying);
  // The closing moment pulls back, to show the last few nested in one another.
  // Over about half of what is left, so a longer close moves for longer.
  const all = model.items.at(-1) ?? last;
  const pull = 0.48 * (model.durationS - all.startS - all.drawS);
  const u = Math.min(1, (t - end) / pull);
  return n - 1 - u * u * (3 - 2 * u) * Math.min(5, n - 1);
}

function drawWarp(
  ctx: CanvasRenderingContext2D,
  model: RecapModel,
  t: number,
  area: Rect,
  colors: Colors,
) {
  const cx = area.x + area.w / 2;
  const cy = area.y + area.h / 2;
  const camera = warpCamera(model, t);
  const reach = Math.min(area.w, area.h) * 0.62;
  // Farthest first, so the near ones are on top.
  for (let i = model.drawn.length - 1; i >= 0; i--) {
    const item = model.drawn[i];
    if (!item) continue;
    const depth = i - camera;
    if (depth > WARP_SEEN || depth < -WARP_PASSED) continue;
    // Each step nearer is bigger by the same factor, and one gone past rushes off the edges.
    const zoom = depth < 0 ? Math.exp(-depth * 1.1) : Math.exp(-depth * 0.3);
    const at = placed(cx, cy, (reach * zoom) / item.shape.radius);
    const f = progress(item, t);
    const passing = depth < 0 ? 1 + depth / WARP_PASSED : 1;
    ctx.globalAlpha = passing * Math.max(0.12, 1 - Math.max(0, depth) / WARP_SEEN);
    ctx.strokeStyle = colors[item.kind];
    ctx.lineWidth = Math.max(2, Math.min(12, 6 * zoom));
    if (f > 0 && f < 1) {
      // Drawn slowly, the whole of it stays faintly in sight under the pen.
      if (model.leadS > 0) {
        ctx.globalAlpha *= 0.4;
        strokeShape(ctx, item.shape, at, 1);
        ctx.globalAlpha /= 0.4;
      }
      strokeActive(ctx, item.shape, at, f, colors[item.kind], 10, colors);
    } else strokeShape(ctx, item.shape, at, 1);
  }
  ctx.globalAlpha = 1;
  ctx.fillStyle = colors.ink;
  ctx.beginPath();
  ctx.arc(cx, cy, 8, 0, Math.PI * 2);
  ctx.fill();
}

const STYLES = { months: drawMonths, glyph: drawGlyph, stack: drawStack, warp: drawWarp };
type LineStyle = keyof typeof STYLES;

/** Three of the year's highlights: the longest of up to two kinds, then the biggest month
 * and the days with something in them. */
export function highlightFigures(model: RecapModel): [string, string][] {
  const { longest, topMonth, activeDays } = model.highlights;
  const longestOf = RECAP_KINDS.filter((kind) => longest[kind] > 0)
    .slice(0, 2)
    .map((kind): [string, string] => [
      formatDistance(longest[kind]),
      `LONGEST ${KIND_LABEL[kind]}`,
    ]);
  return [
    ...longestOf,
    [topMonth === null ? "–" : (MONTHS[topMonth] ?? "–"), "BIGGEST MONTH"],
    [String(activeDays), "ACTIVE DAYS"],
  ].slice(0, 3) as [string, string][];
}

/** A counted-up distance as a big number and its unit, with no decimals to jitter. */
const whole = (metres: number) => Math.round(distanceValue(metres)).toLocaleString("en-US");

function drawFigures(
  ctx: CanvasRenderingContext2D,
  model: RecapModel,
  t: number,
  top: number,
  width: number,
  colors: Colors,
) {
  const totals = totalsAt(model, t);
  const right = width - SIDE;
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  ctx.fillStyle = colors.ink;
  ctx.font = font(900, 250);
  const number = whole(totals.distanceM);
  ctx.fillText(number, SIDE - 6, top + 205);
  const after = SIDE + ctx.measureText(number).width + 16;
  ctx.font = font(900, 70);
  ctx.fillText(distanceUnit().toUpperCase(), after, top + 205);

  const figures: [string, string][] =
    t < model.highlightsFromS
      ? [
          [String(totals.count), activityNoun(model.kinds, totals.count)],
          [String(Math.round(totals.movingS / 3600)), "HOURS MOVING"],
          [formatElevation(totals.elevationGainM), "CLIMBED"],
        ]
      : highlightFigures(model);
  const columns: [number, CanvasTextAlign][] = [
    [SIDE, "left"],
    [width / 2, "center"],
    [right, "right"],
  ];
  figures.forEach(([value, label], i) => {
    const [x, align] = columns[i] ?? [SIDE, "left"];
    ctx.textAlign = align;
    ctx.fillStyle = colors.ink;
    ctx.font = font(900, 70);
    ctx.fillText(value, x, top + 295);
    ctx.fillStyle = colors.muted;
    ctx.font = font(700, 30);
    ctx.fillText(label, x, top + 332);
  });

  const kinds = RECAP_KINDS.filter((kind) => model.items.some((i) => i.kind === kind));
  ctx.textAlign = "left";
  ctx.font = font(700, 36);
  kinds.forEach((kind, i) => {
    const x = SIDE + i * ((width - 2 * SIDE) / 3);
    ctx.fillStyle = colors[kind];
    ctx.fillRect(x, top + 364, 30, 22);
    ctx.fillStyle = colors.ink;
    ctx.fillText(`${KIND_LABEL[kind]}  ${whole(totals.byKind[kind])}`, x + 44, top + 387);
  });
}

export function drawRecap(
  ctx: CanvasRenderingContext2D,
  model: RecapModel,
  look: RecapLook,
  t: number,
) {
  if (look.style === "timeline") {
    drawTimeline(ctx, model, look.size, recapColors[look.theme], t, look.length);
    return;
  }
  if (look.style === "dial") {
    const tiles = look.maps && look.style === "dial" ? tilesFor(model, look.theme) : undefined;
    drawDial(ctx, model, look.size, recapColors[look.theme], t, tiles, look.length);
    return;
  }
  drawLines(ctx, pacedLines(model, look.length), { ...look, style: look.style }, t);
}

function drawLines(
  ctx: CanvasRenderingContext2D,
  model: RecapModel,
  look: RecapLook & { style: LineStyle },
  t: number,
) {
  const { width, height } = RECAP_SIZES[look.size];
  const colors = recapColors[look.theme];
  const story = look.size === "story";
  // A story's top and bottom sit under the app's own buttons, so it keeps clear of them.
  const headTop = story ? 120 : 48;
  const base = footerBase(look.size);
  const footer = measureFooter(ctx, width, base);
  // The totals end 391 below their top; the footer's line follows.
  const figuresTop = footer.ruleY - 415;
  const area = { x: SIDE, y: headTop + 200, w: width - 2 * SIDE, h: figuresTop - headTop - 230 };

  ctx.save();
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.fillStyle = colors.page;
  ctx.fillRect(0, 0, width, height);
  drawContours(ctx, width, height, colors);
  ctx.save();
  // The warp flies past the edges: held between the two rules, it never crosses the words.
  if (look.style === "warp") {
    ctx.beginPath();
    ctx.rect(0, headTop + 173, width, figuresTop - 10 - (headTop + 173));
    ctx.clip();
  }
  STYLES[look.style](ctx, model, t, area, colors);
  ctx.restore();

  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  ctx.fillStyle = colors.ink;
  ctx.font = font(900, 180);
  ctx.fillText(String(model.year), SIDE - 4, headTop + 150);
  ctx.textAlign = "right";
  ctx.font = font(700, 46);
  ctx.fillText("YEAR IN LINES", width - SIDE, headTop + 92);
  ctx.fillStyle = colors.muted;
  ctx.fillText(`JAN – ${MONTHS[model.lastMonth] ?? "DEC"}`, width - SIDE, headTop + 148);
  ctx.fillStyle = colors.faint;
  ctx.fillRect(SIDE, headTop + 170, width - 2 * SIDE, 3);
  ctx.fillRect(SIDE, figuresTop - 10, width - 2 * SIDE, 3);
  drawStripe(ctx, SIDE, headTop + 165, colors);
  drawFigures(ctx, model, t, figuresTop, width, colors);
  drawFooter(ctx, footer, base, width, colors);
  ctx.restore();
}
