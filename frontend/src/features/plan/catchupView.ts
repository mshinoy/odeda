// The catch-up path in words. The backend returns facts and stable codes; this is the only
// place they become sentences, so the wording is tested and changed in one spot.
import type { Catchup, CatchupSession, CatchupWarning } from "@/api/queries/usePlan";
import { standingTitle } from "@/features/plan/steerView";
import { formatDate, formatDecimal, formatPercent, formatWeekday } from "@/lib/format";

/** The label the card carries: the app reads and judges a plan, it does not coach. */
export const SUGGESTION_NOTE =
  "A suggestion from your own numbers, not coaching or medical advice.";

const km = (value: number | null | undefined) => `${formatDecimal(value)} km`;

/** What the path starts from, or why there is none. */
export function catchupHeadline(c: Catchup): string {
  switch (c.status) {
    case "no_race":
      return "No race is ahead, so there is no path to draw.";
    case "no_plan":
      return "The plan has no running left before the race, so there is nothing to adjust.";
    case "no_base":
      return `${km(c.base.avg_weekly_km)} a week over the last four weeks is too little to build a ramp from. It needs a few weeks of running first.`;
    default: {
      const to = c.race
        ? ` to ${c.race.name} on ${formatDate(c.race.date)}, ${c.race.days_to_go} days away`
        : "";
      return `From the ${km(c.base.avg_weekly_km)} a week you really run${to}. Each week is recalculated from what you run.`;
    }
  }
}

/** The rule it follows, so the numbers can be checked. */
export function rulesLine(c: Catchup): string {
  return `Weekly kilometres rise ${c.ramp.weekly_pct}% a week; the long run builds ${c.ramp.long_pct}% a week and never goes past the plan's long run. It moves the plan's own runs and adds none.`;
}

/** Whether the ramp gets to the plan's weeks: said plainly, with the figure it can reach. */
export function shortfallLine(c: Catchup): string | null {
  const s = c.shortfall;
  if (s === null) return null;
  if (s.reaches_plan) return "The ramp reaches every week the plan asks for before the race.";
  const peak = s.plan_overall_peak_km ?? s.plan_peak_km;
  return `The ramp cannot reach the plan's weekly totals before race day. The most it gets to is ${km(s.reachable_peak_km)} in the week of ${formatDate(s.reachable_peak_week)}, against the plan's ${km(peak)}.`;
}

export function longRunLine(c: Catchup): string | null {
  const s = c.shortfall;
  if (s === null || s.long_run_peak_km === null) return null;
  if (s.long_run_reaches_plan) return "The long run reaches the plan's own long runs.";
  return `The longest run it builds to is ${km(s.long_run_peak_km)}, against the plan's ${km(s.long_run_peak_plan_km)}. The long run matters most for a half marathon: it is the one session not to skip.`;
}

/** Beside the "behind" verdict and the adherence figure, so it does not contradict them. */
export function progressLine(c: Catchup): string | null {
  const p = c.progress;
  if (p === null) return null;
  const done =
    p.km_done_pct === null
      ? ""
      : `: ${formatPercent(p.km_done_pct)} of the plan's kilometres over the last four weeks`;
  const adherence =
    p.adherence_4wk === null ? "" : `, ${formatPercent(p.adherence_4wk)} of its sessions credited`;
  const peak =
    p.path_peak_pct_of_plan_peak === null
      ? ""
      : ` Held to the end, it gets to ${formatPercent(p.path_peak_pct_of_plan_peak)} of the plan's peak week.`;
  return `${standingTitle(p.standing)}${done}${adherence}. The path does not change that; it starts from your ${km(p.base_km)} a week, not the plan's.${peak}`;
}

/** This week so far against what the path asks of it. */
export function thisWeekLine(c: Catchup): string | null {
  const p = c.progress;
  if (p === null || p.this_week_path_km === null) return null;
  return `This week: ${km(p.this_week_km)} run of ${km(p.this_week_path_km)}.`;
}

/** A warning in words. It never blocks anything. */
export function warningText(w: CatchupWarning): string {
  switch (w.code) {
    case "recent_jump":
      return `The last 7 days (${km(w.last7_km)}) are ${formatPercent(w.pct ?? null)} above the 7 before (${km(w.prior7_km)}). A rise over about 15% in a week is a lot. This is a warning; the path still stands.`;
    case "above_path":
      return `You ran ${km(w.last7_km)} in the last 7 days, already above this week's ${km(w.path_km)}. The path is a floor built from your four-week average, not a ceiling; it moves up as that average does.`;
    default:
      return "Something about the recent running needs a look.";
  }
}

const ROLE_NOTE: Record<string, string> = {
  key: "matters most",
  skippable: "skip first",
  race: "the race",
};

export function roleNote(role: string): string | null {
  return ROLE_NOTE[role] ?? null;
}

/** "Fri 11 Dec · long run · 8.0 km (plan 11.3)". */
export function sessionLine(s: CatchupSession): string {
  const title = s.kind === "long" ? "Long run" : s.kind === "race" ? "Race" : "Run";
  const day = `${formatWeekday(s.day)} ${formatDate(s.day)} · ${title}`;
  if (s.suggested_km < 0.05) return `${day} · none needed (plan ${km(s.plan_km)})`;
  const against =
    Math.abs(s.suggested_km - s.plan_km) < 0.05 ? "" : ` (plan ${formatDecimal(s.plan_km)})`;
  return `${day} · ${km(s.suggested_km)}${against}`;
}
