import type { RaceReview } from "@/api/queries/usePlan";

type RecoveryDay = NonNullable<RaceReview["recovery"]>["plan"][number];

/** The calendar day `offset` days after `iso`, as an ISO date. Works in UTC so a clock
 *  change between the race and the recovery block cannot move a day. */
export function addDays(iso: string, offset: number): string {
  const [y = 0, m = 1, d = 1] = iso.split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d + offset)).toISOString().slice(0, 10);
}

/** The recovery block with each day's date, for the list on the page. */
export function recoveryWithDates(
  raceDate: string,
  plan: readonly RecoveryDay[],
): (RecoveryDay & { day: string })[] {
  return plan.map((d) => ({ ...d, day: addDays(raceDate, d.offset) }));
}
