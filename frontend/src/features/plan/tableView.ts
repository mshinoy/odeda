// What the follow-a-plan preview says, in words. Pure, so the lines the owner must not click
// past (unreadable cells, a refused plan, the calendar going quiet for some sports) are
// tested rather than hoped for.
import type { PlanTableSummary } from "@/api/queries/usePlan";
import { formatDate } from "@/lib/format";

export const WEEKDAYS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];

export interface TableLine {
  text: string;
  /** A warning is the one thing the owner should not click past. */
  warning?: boolean;
}

function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

const SPORT_WORDS: Record<string, string> = {
  running: "running",
  cross: "cross-training",
  cycling: "cycling",
  swimming: "swimming",
  walking: "walking",
  strength: "strength",
};

/** "running and cross-training". */
export function sportsPhrase(sports: readonly string[]): string {
  const words = sports.map((s) => SPORT_WORDS[s] ?? s);
  if (words.length <= 1) return words.join("");
  return `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

export function previewLines(p: PlanTableSummary): TableLine[] {
  const lines: TableLine[] = [];
  if (p.refused) lines.push({ text: p.refused, warning: true });
  lines.push({
    text:
      `Takes over from ${formatDate(p.effective_day)}: ${plural(p.sessions, "session", "sessions")}, ` +
      `${formatDate(p.first_day)} to ${formatDate(p.last_day)}.`,
  });
  if (p.skipped_before > 0) {
    lines.push({
      text:
        `${plural(p.skipped_before, "earlier session", "earlier sessions")} left out: weeks before ` +
        `${formatDate(p.effective_day)} keep the calendar's numbers and how they were judged.`,
    });
  }
  if (p.goal) {
    lines.push({ text: `Goal race: ${p.goal.name}, ${formatDate(p.goal.date)}.` });
  }
  lines.push({
    text:
      `Judged from this plan: ${sportsPhrase(p.sports)}. Everything else (the gym, a ride on another day) ` +
      "is still judged from your calendar." +
      (p.calendar_set_aside > 0
        ? ` ${plural(p.calendar_set_aside, "calendar session", "calendar sessions")} of those sports stop counting while the plan is on.`
        : ""),
  });
  if (p.replaces.length > 0) {
    lines.push({
      text: `Stops the plan you follow now (${p.replaces.join(", ")}) where this one takes over.`,
    });
  }
  for (const w of p.warnings) lines.push({ text: w, warning: true });
  return lines;
}

const ROLE_WORDS: Record<string, string> = {
  long: "long run",
  run: "run",
  "run-or-cross": "run or cross",
  cross: "cross",
  gym: "gym",
  "optional-run": "optional run",
};

/** "Sunday, the long run". */
export function planDayLabel(row: PlanTableSummary["layout"][number]): string {
  return `${WEEKDAYS[row.plan_weekday] ?? row.plan_day}, ${ROLE_WORDS[row.role] ?? row.role}`;
}

/** The layout as the API takes it: the plan's weekday to the owner's. */
export function layoutBody(rows: PlanTableSummary["layout"]): Record<string, number> {
  return Object.fromEntries(rows.map((r) => [String(r.plan_weekday), r.my_weekday]));
}

/** The same layout with one plan weekday sent to another of the owner's. */
export function withDay(
  rows: PlanTableSummary["layout"],
  planWeekday: number,
  myWeekday: number,
): Record<string, number> {
  return { ...layoutBody(rows), [String(planWeekday)]: myWeekday };
}
