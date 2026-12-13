import type { WeeklyKmWeek } from "@/charts/plan/buildWeeklyKmOption";

/** The window the card opens on: six weeks behind this one, this one, two ahead. */
export const WINDOW_BEFORE = 6;
export const WINDOW_AFTER = 2;
export const WINDOW_LENGTH = WINDOW_BEFORE + 1 + WINDOW_AFTER;
/** How far an arrow moves the window. Less than its length, so each view overlaps the last. */
export const WINDOW_STEP = 4;
/** Weeks shown past the goal race's own week, when there is one. */
const AFTER_RACE = 2;

function addDays(iso: string, n: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y ?? 1970, (m ?? 1) - 1, (d ?? 1) + n)).toISOString().slice(0, 10);
}

/** The Monday on or before `iso` (ISO weeks run Monday to Sunday). */
export function mondayOf(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  const weekday = new Date(Date.UTC(y ?? 1970, (m ?? 1) - 1, d ?? 1)).getUTCDay();
  return addDays(iso, -((weekday + 6) % 7));
}

/** Whole weeks from one Monday to another (negative when `to` is earlier). */
export function weeksBetween(from: string, to: string): number {
  return Math.round((Date.parse(to) - Date.parse(from)) / (7 * 86_400_000));
}

export function addWeeks(monday: string, weeks: number): string {
  return addDays(monday, weeks * 7);
}

/**
 * How far the window may move, in weeks from where it opens (negative is earlier).
 *
 * Earlier stops at the first week with any data. Later stops at the week of the goal race
 * plus a couple, or at the last week the plan or the runs mention when there is no race.
 * A history shorter than the window, or a plan that ends sooner, leaves nothing to scroll
 * that way, so the bound is never on the wrong side of zero.
 */
export function windowBounds(
  weeks: readonly WeeklyKmWeek[],
  thisStart: string,
  raceDate: string | null,
): { min: number; max: number } {
  const opensAt = addWeeks(thisStart, -WINDOW_BEFORE);
  const closesAt = addWeeks(thisStart, WINDOW_AFTER);
  const first = weeks[0]?.start;
  const last = weeks[weeks.length - 1]?.start;
  const limit = raceDate ? addWeeks(mondayOf(raceDate), AFTER_RACE) : last;
  return {
    min: first ? Math.min(0, weeksBetween(opensAt, first)) : 0,
    max: limit ? Math.max(0, weeksBetween(closesAt, limit)) : 0,
  };
}

/** `offset` moved by `step` weeks, held inside the bounds. */
export function moveWindow(
  offset: number,
  step: number,
  bounds: { min: number; max: number },
): number {
  return Math.min(bounds.max, Math.max(bounds.min, offset + step));
}

/**
 * The weeks in the window, every one of them: a week with no run is a bar of zero and a
 * week the plan never mentioned has no line, rather than the axis skipping it (the series
 * is only the weeks that have something to say). Beyond the plan the line simply ends, and
 * with no data at all the axis stays, empty.
 */
export function windowWeeks(
  weeks: readonly WeeklyKmWeek[],
  thisStart: string,
  offset: number,
): WeeklyKmWeek[] {
  const byStart = new Map(weeks.map((w) => [w.start, w]));
  const opens = addWeeks(thisStart, offset - WINDOW_BEFORE);
  return Array.from({ length: WINDOW_LENGTH }, (_, i) => {
    const start = addWeeks(opens, i);
    return byStart.get(start) ?? { start, km: 0, plannedKm: null };
  });
}

/** What the controls show: an arrow is disabled at its end, "This week" only once moved. */
export function windowControls(
  offset: number,
  bounds: { min: number; max: number },
): { canGoEarlier: boolean; canGoLater: boolean; showBack: boolean } {
  return {
    canGoEarlier: offset > bounds.min,
    canGoLater: offset < bounds.max,
    showBack: offset !== 0,
  };
}
