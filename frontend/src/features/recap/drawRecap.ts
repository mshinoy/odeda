// One frame of the recap on a canvas. The preview and the video both come from here, so what
// is on the page is what is saved.
import { recapColors, type Theme } from "@/design/tokens";
import contours from "@/welcome/contours.svg?raw";
import {
  DRAW_S,
  HIGHLIGHTS_FROM_S,
  progress,
  RECAP_KINDS,
  totalsAt,
  type Point,
  type RecapModel,
  type Shape,
} from "@/features/recap/recapModel";
import { distanceUnit, distanceValue, formatDistance, formatElevation } from "@/lib/format";

export type RecapStyle = "months" | "glyph" | "stack" | "warp";
export type RecapSize = "feed" | "story";

export const RECAP_SIZES: Record<RecapSize, { width: number; height: number }> = {
  feed: { width: 1080, height: 1440 },
  story: { width: 1080, height: 1920 },
};

export interface RecapLook {
  style: RecapStyle;
  size: RecapSize;
  theme: Theme;
}

export const RECAP_FONT = '"Barlow Condensed", "Geist Variable", sans-serif';
const MARK = "ഓടെടാ";
const MARK_FONT = '800 52px "Anek Malayalam"';

/** Loads the faces the canvas uses, before anything is drawn with them. */
export const loadRecapFonts = () =>
  Promise.all([
    ...[600, 700, 900].map((w) => document.fonts.load(`italic ${w} 40px "Barlow Condensed"`)),
    // The sample text picks the Malayalam part of the font, which a bare load would skip.
    document.fonts.load(MARK_FONT, MARK),
  ]);

/** The map-like lines behind everything, made once. Absent where there is no `Path2D`. */
let contourPath: Path2D | null | undefined;
const contourLines = () =>
  (contourPath ??=
    typeof Path2D === "undefined" ? null : new Path2D(/ d="([^"]+)"/.exec(contours)?.[1] ?? ""));
/** The size the lines were drawn for. */
const CONTOUR_W = 800;
const CONTOUR_H = 1200;

function drawContours(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  colors: Colors,
) {
  const path = contourLines();
  if (!path) return;
  const scale = Math.max(width / CONTOUR_W, height / CONTOUR_H);
  ctx.save();
  ctx.scale(scale, scale);
  ctx.strokeStyle = colors.contour;
  ctx.lineWidth = 1.2;
  ctx.globalAlpha = 0.6;
  ctx.stroke(path);
  ctx.restore();
}

/** The front page's loop, from `public/favicon-mark.svg`, and where its drawing sits. */
const LOOP = "M43 16C62 14 72 29 68 44S53 66 34 63S12 48 15 34S27 18 43 16Z";
const LOOP_BOX = { x: 7, y: 9, w: 69, h: 62 };
const SITE = "odeda.run/wrapped";
/** A story's reply bar covers about this share of its foot. */
export const STORY_CLEAR = 0.14;
/** The baseline of the footer's last line: clear of the reply bar on a story. */
export const footerBase = (size: RecapSize) => {
  const { height } = RECAP_SIZES[size];
  return Math.round(size === "story" ? height * (1 - STORY_CLEAR) - 8 : height - 36);
};

const LOGO = { w: 54, h: 48, gap: 16 };
/** The least room between the name and the address when they share a line. */
const FOOTER_GAP = 40;
const NAME = "ODEDA  |  ";

/** Where the two halves of the footer go: side by side when both fit with room between,
 * otherwise the address on a line of its own, centred, so they can never collide. */
export function footerLayout(brandW: number, siteW: number, room: number, base: number) {
  const stacked = brandW + FOOTER_GAP + siteW > room;
  const brandBase = stacked ? base - 62 : base;
  return {
    stacked,
    brandBase,
    brandX: stacked ? SIDE + (room - brandW) / 2 : SIDE,
    siteX: SIDE + (stacked ? (room - siteW) / 2 : room - siteW),
    /** The thin line above it all. */
    ruleY: brandBase - 68,
  };
}

/** Measures the footer's words and says where they go. */
function measureFooter(ctx: CanvasRenderingContext2D, width: number, base: number) {
  ctx.font = font(900, 52);
  const nameW = ctx.measureText(NAME).width;
  const siteW = ctx.measureText(SITE).width;
  ctx.font = MARK_FONT;
  const markW = ctx.measureText(MARK).width;
  const brandW = LOGO.w + LOGO.gap + nameW + markW;
  return { nameW, ...footerLayout(brandW, siteW, width - 2 * SIDE, base) };
}

/** Who made it and where to make one: a thin line, the loop and name, and the address. */
function drawFooter(
  ctx: CanvasRenderingContext2D,
  at: ReturnType<typeof measureFooter>,
  base: number,
  width: number,
  colors: Colors,
) {
  ctx.fillStyle = colors.faint;
  ctx.fillRect(SIDE, at.ruleY, width - 2 * SIDE, 2);
  if (typeof Path2D !== "undefined") {
    ctx.save();
    ctx.translate(at.brandX, at.brandBase - 42);
    ctx.scale(LOGO.w / LOOP_BOX.w, LOGO.h / LOOP_BOX.h);
    ctx.translate(-LOOP_BOX.x, -LOOP_BOX.y);
    ctx.strokeStyle = colors.run;
    ctx.lineWidth = 11;
    ctx.stroke(new Path2D(LOOP));
    ctx.beginPath();
    ctx.arc(63, 24, 8.5, 0, Math.PI * 2);
    ctx.fillStyle = colors.stripe;
    ctx.fill();
    ctx.strokeStyle = colors.page;
    ctx.lineWidth = 3;
    ctx.stroke();
    ctx.restore();
  }
  const x = at.brandX + LOGO.w + LOGO.gap;
  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";
  ctx.font = font(900, 52);
  ctx.fillStyle = colors.ink;
  ctx.fillText(NAME, x, at.brandBase);
  ctx.fillStyle = colors.run;
  ctx.fillText(SITE, at.siteX, base);
  ctx.font = MARK_FONT;
  ctx.fillStyle = colors.ink;
  ctx.fillText(MARK, x + at.nameW, at.brandBase);
}

/** Three slanted pink bars, getting shorter: speed. */
function drawStripe(ctx: CanvasRenderingContext2D, x: number, y: number, colors: Colors) {
  ctx.fillStyle = colors.stripe;
  let left = x;
  for (const w of [150, 56, 28]) {
    ctx.beginPath();
    ctx.moveTo(left + 9, y);
    ctx.lineTo(left + w + 9, y);
    ctx.lineTo(left + w, y + 14);
    ctx.lineTo(left, y + 14);
    ctx.fill();
    left += w + 14;
  }
}

const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
const KIND_LABEL = { run: "RUN", ride: "RIDE", walk: "WALK" } as const;
const SIDE = 64;
/** How many routes the warp shows ahead of the camera, and behind it. */
const WARP_SEEN = 10;
const WARP_PASSED = 2.5;

interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

type Colors = (typeof recapColors)[Theme];

const font = (weight: number, px: number) => `italic ${weight} ${px}px ${RECAP_FONT}`;

/** Strokes the first `part` (0 to 1) of a shape and returns where the pen is. */
function strokeShape(
  ctx: CanvasRenderingContext2D,
  shape: Shape,
  at: (p: Point) => Point,
  part: number,
): Point | null {
  const lengths = shape.pieces.map((piece) =>
    piece.reduce((sum, p, i) => {
      const q = piece[i - 1];
      return q ? sum + Math.hypot(p[0] - q[0], p[1] - q[1]) : 0;
    }, 0),
  );
  let left = lengths.reduce((a, b) => a + b, 0) * part;
  let pen: Point | null = null;
  ctx.beginPath();
  for (const piece of shape.pieces) {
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

/** A route being drawn: a soft glow, the line, and a dot at the pen. */
function strokeActive(
  ctx: CanvasRenderingContext2D,
  shape: Shape,
  at: (p: Point) => Point,
  part: number,
  color: string,
  width: number,
  colors: Colors,
) {
  const eased = part * part * (3 - 2 * part);
  ctx.strokeStyle = color;
  ctx.globalAlpha = 0.25;
  ctx.lineWidth = width * 2.4;
  strokeShape(ctx, shape, at, eased);
  ctx.globalAlpha = 1;
  ctx.lineWidth = width;
  const pen = strokeShape(ctx, shape, at, eased);
  if (!pen) return;
  ctx.fillStyle = colors.ink;
  ctx.beginPath();
  ctx.arc(pen[0], pen[1], width * 1.1, 0, Math.PI * 2);
  ctx.fill();
}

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
      const age = Math.min(1, (t - item.startS - DRAW_S) / 1.5);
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
  const flying = span > 0 ? ((t - first.startS) / span) * (n - 1) : 0;
  const end = last.startS + DRAW_S;
  if (t <= end) return Math.min(n - 1, flying);
  // The closing moment pulls back, to show the last few nested in one another.
  const u = Math.min(1, (t - end) / 1.2);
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
    if (f > 0 && f < 1) strokeActive(ctx, item.shape, at, f, colors[item.kind], 10, colors);
    else strokeShape(ctx, item.shape, at, 1);
  }
  ctx.globalAlpha = 1;
  ctx.fillStyle = colors.ink;
  ctx.beginPath();
  ctx.arc(cx, cy, 8, 0, Math.PI * 2);
  ctx.fill();
}

const STYLES = { months: drawMonths, glyph: drawGlyph, stack: drawStack, warp: drawWarp };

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

  const { longestRunM, longestRideM, topMonth } = model.highlights;
  const figures: [string, string][] =
    t < HIGHLIGHTS_FROM_S
      ? [
          [String(totals.count), "ACTIVITIES"],
          [String(Math.round(totals.movingS / 3600)), "HOURS MOVING"],
          [formatElevation(totals.elevationGainM), "CLIMBED"],
        ]
      : [
          [longestRunM > 0 ? formatDistance(longestRunM) : "–", "LONGEST RUN"],
          [longestRideM > 0 ? formatDistance(longestRideM) : "–", "LONGEST RIDE"],
          [topMonth === null ? "–" : (MONTHS[topMonth] ?? "–"), "BIGGEST MONTH"],
        ];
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
