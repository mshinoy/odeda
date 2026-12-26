// The moving parts of the public page: lines that draw themselves behind the headline, the
// sample video that plays beside it, and a thumbnail for each style.
import { useEffect, useRef } from "react";
import {
  drawRecap,
  loadRecapFonts,
  PLACE_STYLES,
  RECAP_SIZES,
  recapDuration,
  type RecapLook,
} from "@/features/recap/drawRecap";
import { STYLES } from "@/features/recap/options";
import { DURATION_S, type RecapModel } from "@/features/recap/recapModel";

const stillness = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

const ROUTES: [string, string][] = [
  ["run", "M-40 120 C 160 40, 240 220, 420 150 S 660 20, 760 160 S 1040 260, 1240 90"],
  ["ride", "M-40 360 C 120 300, 200 460, 380 400 S 520 220, 700 330 S 1000 470, 1240 340"],
  ["walk", "M-40 520 C 180 600, 300 430, 500 520 S 800 640, 920 500 S 1100 420, 1240 520"],
];

export function RouteBackdrop() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 1200 640"
      preserveAspectRatio="xMidYMid slice"
      className="pointer-events-none absolute inset-0 -z-10 h-full w-full opacity-35"
    >
      {ROUTES.map(([kind, path], i) => (
        <path
          key={kind}
          d={path}
          pathLength={1}
          fill="none"
          strokeWidth={4}
          strokeLinecap="round"
          className="route-draw"
          style={{ stroke: `var(--make-${kind})`, animationDelay: `${i * 0.9}s` }}
        />
      ))}
    </svg>
  );
}

/** The styles the reel plays: those that need no list of places. */
const REEL = STYLES.filter(([style]) => !PLACE_STYLES.includes(style));

/** The sample year playing through the line styles, a little faster than the real video. */
export function HeroReel({ model }: { model: RecapModel }) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const ctx = ref.current?.getContext("2d");
    if (!ctx) return;
    const look = (style: number): RecapLook => ({
      style: REEL[style % REEL.length]?.[0] ?? "months",
      size: "story",
      theme: "dark",
    });
    let frame = 0;
    let started: number | null = null;
    let cancelled = false;
    const tick = (now: number) => {
      started ??= now;
      const elapsed = ((now - started) / 1000) * 1.6;
      const length = DURATION_S + 1.5;
      drawRecap(
        ctx,
        model,
        look(Math.floor(elapsed / length)),
        Math.min(DURATION_S, elapsed % length),
      );
      frame = requestAnimationFrame(tick);
    };
    void loadRecapFonts().finally(() => {
      if (cancelled) return;
      if (stillness()) drawRecap(ctx, model, look(0), 12.5);
      else frame = requestAnimationFrame(tick);
    });
    return () => {
      cancelled = true;
      cancelAnimationFrame(frame);
    };
  }, [model]);
  const { width, height } = RECAP_SIZES.story;
  return (
    <canvas
      ref={ref}
      width={width}
      height={height}
      role="img"
      aria-label="A sample year video"
      className="reel-float h-[42svh] w-auto rounded-[1.5rem] border-4 shadow-2xl md:h-auto md:w-[320px] md:rounded-[2rem]"
    />
  );
}

const SCALE = 0.25;
const ABOUT: Record<string, string> = {
  months: "A calendar that fills itself",
  glyph: "Every activity as a letter",
  stack: "All routes, one knot",
  warp: "Fly through your year",
  timeline: "Day by day, city by city",
  dial: "Place by place, round the year",
};

export function StylePicker({
  model,
  look,
  onPick,
}: {
  model: RecapModel;
  look: RecapLook;
  onPick: (style: RecapLook["style"]) => void;
}) {
  return (
    <div
      role="radiogroup"
      aria-label="Style"
      className="grid w-full grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-6"
    >
      {STYLES.map(([style, name]) => (
        <button
          key={style}
          type="button"
          role="radio"
          aria-checked={look.style === style}
          onClick={() => onPick(style)}
          className="bg-card hover:border-muted-foreground flex flex-col items-center gap-2 rounded-xl border-2 p-2 transition hover:-translate-y-1 aria-checked:border-[var(--make-run)]"
        >
          <Thumb model={model} look={{ ...look, style }} />
          <span className="display text-xl">{name}</span>
          <span className="text-muted-foreground text-center text-xs">{ABOUT[style]}</span>
        </button>
      ))}
    </div>
  );
}

/** A small canvas has no use for more than this, and four of them share one phone. */
const THUMB_FRAME_MS = 1000 / 30;

/** The real drawing on a loop, so a thumbnail shows how its style moves. Drawn only while
 * on screen, and a single still for those who ask for less movement. */
function Thumb({ model, look }: { model: RecapModel; look: RecapLook }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const { width, height } = RECAP_SIZES[look.size];
  const { style, size, theme } = look;
  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    let cancelled = false;
    let visible = false;
    let ready = false;
    let frame = 0;
    let drawn = 0;
    const duration = recapDuration(model, { style });
    // The warp and the timeline are best caught mid-flight; the others once all is drawn.
    const still =
      style === "warp" ? 7 : style === "timeline" || style === "dial" ? duration * 0.45 : 12.5;
    const draw = (t: number) => {
      ctx.setTransform(SCALE, 0, 0, SCALE, 0, 0);
      drawRecap(ctx, model, { style, size, theme }, t);
    };
    const tick = (now: number) => {
      frame = requestAnimationFrame(tick);
      if (now - drawn < THUMB_FRAME_MS - 2) return;
      drawn = now;
      draw(Math.min(duration, ((now / 1000) * 1.6) % (duration + 1.5)));
    };
    const run = () => {
      cancelAnimationFrame(frame);
      if (ready && visible && !stillness()) frame = requestAnimationFrame(tick);
    };
    const watch = new IntersectionObserver(([entry]) => {
      visible = entry?.isIntersecting ?? false;
      run();
    });
    void loadRecapFonts().finally(() => {
      if (cancelled) return;
      ready = true;
      draw(still);
      watch.observe(canvas);
    });
    return () => {
      cancelled = true;
      watch.disconnect();
      cancelAnimationFrame(frame);
    };
  }, [model, style, size, theme]);
  return (
    <canvas
      ref={ref}
      width={width * SCALE}
      height={height * SCALE}
      aria-hidden
      className="h-auto w-full rounded-md"
    />
  );
}
