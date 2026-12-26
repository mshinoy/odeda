// What every recap style draws with: the faces, the lines behind, the footer, and routes
// being stroked. No style of its own lives here.
import type { recapColors, Theme } from "@/design/tokens";
import type { Point, RecapKind, Shape } from "@/features/recap/recapModel";
import contours from "@/welcome/contours.svg?raw";

export type RecapSize = "feed" | "story";

export const RECAP_SIZES: Record<RecapSize, { width: number; height: number }> = {
  feed: { width: 1080, height: 1440 },
  story: { width: 1080, height: 1920 },
};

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

export function drawContours(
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
export function measureFooter(ctx: CanvasRenderingContext2D, width: number, base: number) {
  ctx.font = font(900, 52);
  const nameW = ctx.measureText(NAME).width;
  const siteW = ctx.measureText(SITE).width;
  ctx.font = MARK_FONT;
  const markW = ctx.measureText(MARK).width;
  const brandW = LOGO.w + LOGO.gap + nameW + markW;
  return { nameW, ...footerLayout(brandW, siteW, width - 2 * SIDE, base) };
}

/** Who made it and where to make one: a thin line, the loop and name, and the address. */
export function drawFooter(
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
export function drawStripe(ctx: CanvasRenderingContext2D, x: number, y: number, colors: Colors) {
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

export const MONTHS = [
  "JAN",
  "FEB",
  "MAR",
  "APR",
  "MAY",
  "JUN",
  "JUL",
  "AUG",
  "SEP",
  "OCT",
  "NOV",
  "DEC",
];
export const KIND_LABEL = { run: "RUN", ride: "RIDE", walk: "WALK" } as const;

/** What the counted things are called: "RUNS" when only runs were picked. */
export function activityNoun(kinds: readonly RecapKind[], count: number): string {
  const [only] = kinds;
  const word = kinds.length === 1 && only ? KIND_LABEL[only] : "ACTIVITY";
  if (count === 1) return word;
  return word === "ACTIVITY" ? "ACTIVITIES" : `${word}S`;
}
export const SIDE = 64;
export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

export type Colors = (typeof recapColors)[Theme];

export const font = (weight: number, px: number) => `italic ${weight} ${px}px ${RECAP_FONT}`;

/** Strokes the first `part` (0 to 1) of a shape and returns where the pen is. */
export function strokeShape(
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
export function strokeActive(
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
