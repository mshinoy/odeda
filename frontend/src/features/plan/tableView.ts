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
  if (p.alongside.length > 0) {
    lines.push({ text: `Runs beside ${p.alongside.join(", ")}, which it does not compete with.` });
  }
  const swim = Math.max(0, ...p.weekly.map((w) => w.swim_m ?? 0));
  if (swim > 0) {
    lines.push({ text: `Swimming is judged by distance: up to ${swim} m in a week.` });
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

const SHORT_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

/** A blank plan grid: a row per week, seven cells each. */
export function emptyGrid(weeks: number): string[][] {
  return Array.from({ length: weeks }, () => Array.from({ length: 7 }, () => ""));
}

/**
 * The pasted text as a grid to edit (a row per week, Monday to Sunday), or null when it is
 * not that shape: a file with one row per session has no grid to show, and is edited as text.
 */
export function textToGrid(text: string): string[][] | null {
  const lines = text.split(/\r?\n/).filter((l) => l.trim() !== "");
  if (lines.length === 0) return emptyGrid(6);
  const rows: string[][] = [];
  for (const line of lines) {
    const parts = (line.includes("\t") ? line.split("\t") : line.split(",")).map((p) =>
      p.trim().replace(/^"|"$/g, ""),
    );
    const m = /^(?:week\s*)?(\d{1,2})$/i.exec(parts[0] ?? "");
    if (m === null || Number(m[1]) !== rows.length + 1) {
      if (rows.length === 0 && /^week$/i.test(parts[0] ?? "")) {
        const named = parts.slice(1).filter((p) => SHORT_DAYS.includes(p.slice(0, 3)));
        if (named.length >= 5) continue; // the header row
        return null; // "week, day, session": one row per session
      }
      if (rows.length > 0) break; // what follows the table is not part of it
      return null;
    }
    rows.push(Array.from({ length: 7 }, (_, i) => parts[i + 1] ?? ""));
  }
  return rows.length > 0 ? rows : null;
}

/** The grid back as text the preview reads: tab-separated, with its header row. */
export function gridToText(rows: readonly (readonly string[])[]): string {
  const head = ["Week", ...SHORT_DAYS].join("\t");
  const body = rows.map((cells, i) => [String(i + 1), ...cells.map((c) => c.trim() || "Rest")].join("\t"));
  return [head, ...body].join("\n");
}
