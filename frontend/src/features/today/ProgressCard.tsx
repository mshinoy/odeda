import { useMemo, useState, type KeyboardEvent } from "react";
import { EChart } from "@/charts/EChart";
import { buildWeeklyKmOption, type WeeklyKmWeek } from "@/charts/plan/buildWeeklyKmOption";
import { useTokens } from "@/design/theme";
import { useElementHeight } from "@/features/today/useElementHeight";
import {
  moveWindow,
  WINDOW_STEP,
  windowBounds,
  windowControls,
  windowWeeks,
} from "@/features/today/weeklyKmWindow";
import { distanceUnit } from "@/lib/format";

const BUTTON =
  "text-ink-secondary hover:bg-muted hover:text-ink focus-visible:ring-ring disabled:text-ink-secondary/40 disabled:hover:bg-transparent inline-flex h-7 shrink-0 whitespace-nowrap min-w-7 items-center justify-center rounded-md px-1.5 text-sm focus-visible:ring-2 focus-visible:outline-none disabled:cursor-default";

/**
 * Weeks of kilometres, the bars against the plan's line. Opens on six weeks behind this
 * one and two ahead; the arrows (or the arrow keys) slide that window by a few weeks, as
 * far back as there is data and as far on as the race. The y-axis fits the weeks in view,
 * so a quiet stretch is not flattened by a busy one off screen.
 */
export function ProgressCard({
  weeklyKm,
  thisStart,
  raceDate,
}: {
  /** Every week there is to show, oldest first: runs and the plan's weeks together. */
  weeklyKm: readonly WeeklyKmWeek[];
  thisStart: string;
  raceDate: string | null;
}) {
  const tokens = useTokens();
  const { ref, height } = useElementHeight<HTMLDivElement>(80);
  const [offset, setOffset] = useState(0);
  const bounds = useMemo(
    () => windowBounds(weeklyKm, thisStart, raceDate),
    [weeklyKm, thisStart, raceDate],
  );
  const at = Math.min(bounds.max, Math.max(bounds.min, offset));
  const option = useMemo(
    () =>
      buildWeeklyKmOption({
        weeks: windowWeeks(weeklyKm, thisStart, at),
        tokens,
        currentStart: thisStart,
      }),
    [weeklyKm, thisStart, at, tokens],
  );
  if (weeklyKm.length === 0) return null;

  const controls = windowControls(at, bounds);
  const move = (step: number) => setOffset(moveWindow(at, step, bounds));
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === "ArrowLeft") move(-WINDOW_STEP);
    else if (e.key === "ArrowRight") move(WINDOW_STEP);
    else return;
    e.preventDefault();
  };

  return (
    <figure
      className="bg-card shadow-card flex min-h-0 flex-1 flex-col gap-1 rounded-2xl border px-6 py-3"
      onKeyDown={onKeyDown}
    >
      <div className="flex items-center justify-between gap-2">
        <figcaption className="text-base font-semibold">
          Weekly {distanceUnit()}, against the plan
        </figcaption>
        <div className="flex items-center gap-1" role="group" aria-label="Move the weeks shown">
          {controls.showBack && (
            <button type="button" className={`${BUTTON} text-xs`} onClick={() => setOffset(0)}>
              This week
            </button>
          )}
          <button
            type="button"
            className={BUTTON}
            aria-label="Earlier weeks"
            disabled={!controls.canGoEarlier}
            onClick={() => move(-WINDOW_STEP)}
          >
            ‹
          </button>
          <button
            type="button"
            className={BUTTON}
            aria-label="Later weeks"
            disabled={!controls.canGoLater}
            onClick={() => move(WINDOW_STEP)}
          >
            ›
          </button>
        </div>
      </div>
      <div ref={ref} className="min-h-[6.25rem] flex-1">
        <EChart option={option} height={height} />
      </div>
    </figure>
  );
}
