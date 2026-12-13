// What the Today page says, worked out in one testable place. The backend decides what
// was done and what was missed; this decides only how a week and a night of sleep read.
import type { PlanSession, PlanVerdict } from "@/api/queries/usePlan";
import type { DailyRow } from "@/api/queries/useHealth";
import type { ActivityKind } from "@/lib/activityKind";
import { formatDistance, formatWeekday } from "@/lib/format";

/** The plan names sports differently from Garmin's activity types; both end as a kind. */
const KIND_BY_PLAN_SPORT: Readonly<Record<string, ActivityKind>> = {
  running: "run",
  cycling: "ride",
  swimming: "swim",
  strength: "strength",
  walking: "walk",
  // A plan's cross session is a ride, swim or walk; the card shows it as one session.
  cross: "other",
};

export interface DaySession {
  title: string;
  kind: ActivityKind;
  verdict: PlanVerdict;
  /** "Done · 5.6 km", "Short · 1.5 of 8 km", "Missed"; empty for a session still to come. */
  outcome: string;
  /** What a session still to come asks for, "6.4 km"; empty once it has an outcome. */
  target: string;
  optional: boolean;
}

export interface DayView {
  day: string;
  weekday: string;
  /** Day of the month. */
  date: number;
  isToday: boolean;
  /** Worst thing that happened that day, for the tile's tint; null while nothing has. */
  tone: "good" | "warning" | "critical" | null;
  sessions: DaySession[];
}

function outcomeLine(session: PlanSession): string {
  const actual = session.actual_m !== null ? formatDistance(session.actual_m) : null;
  const asked = session.planned_min_m !== null ? formatDistance(session.planned_min_m) : null;
  switch (session.verdict) {
    case "done":
      return actual ? `Done · ${actual}` : "Done";
    case "short":
      return actual && asked ? `Short · ${actual} of ${asked}` : "Short";
    case "missed":
      return "Missed";
    case "substituted":
      return "Swapped";
    case "rest-kept":
      return "Rest";
    case "rest-broken":
      return "Ran on a rest day";
    case "upcoming":
      return "";
  }
}

/**
 * The tile's tint, judged from the sessions that count (not optional, not ignored, not still
 * to come). The rule for mixed days (T172): a day is red only when nothing counted was done,
 * that is, every counted session was missed. A day with at least one done session is not red,
 * whatever else happened: green, or amber when another session was only short (or a run on a
 * rest day). A missed session is shown red on its own line (see `sessionTone`), not on the tile.
 * An optional session skipped is not a miss; one done turns a day green when nothing else
 * counts; a day still to come has no tint.
 */
function dayTone(sessions: readonly PlanSession[]): DayView["tone"] {
  const counted = sessions.filter(
    (s) => !s.optional && !s.ignored && s.verdict !== "upcoming" && s.verdict !== "rest-kept",
  );
  // An optional session that was done is good news; one skipped is not held against the day.
  if (counted.length === 0) {
    return sessions.some((s) => s.optional && !s.ignored && s.verdict === "done") ? "good" : null;
  }
  const doneOptional = sessions.some((s) => s.optional && !s.ignored && s.verdict === "done");
  if (counted.every((s) => s.verdict === "missed") && !doneOptional) return "critical";
  if (counted.some((s) => s.verdict === "short" || s.verdict === "rest-broken")) return "warning";
  return "good";
}

/**
 * The colour of one session's own outcome words: red for a missed session that counts, so a
 * half-done day shows exactly which part was missed. A skipped optional session stays neutral.
 */
export function sessionTone(
  s: Pick<DaySession, "verdict" | "optional" | "outcome">,
): DayView["tone"] {
  if (!s.outcome) return null;
  switch (s.verdict) {
    case "done":
    case "substituted":
      return "good";
    case "missed":
      return s.optional ? null : "critical";
    case "short":
    case "rest-broken":
      return "warning";
    default:
      return null;
  }
}

function addDays(iso: string, n: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  const date = new Date(Date.UTC(y ?? 1970, (m ?? 1) - 1, (d ?? 1) + n));
  return date.toISOString().slice(0, 10);
}

/** Seven tiles from a Monday, each with that day's sessions and what became of them. */
export function weekDays(
  start: string,
  sessions: readonly PlanSession[],
  today: string,
): DayView[] {
  return Array.from({ length: 7 }, (_, i) => {
    const day = addDays(start, i);
    const mine = sessions.filter((s) => s.day === day && s.sport !== "rest");
    return {
      day,
      weekday: formatWeekday(day),
      date: Number(day.slice(8, 10)),
      isToday: day === today,
      tone: dayTone(mine),
      sessions: mine.map((s) => ({
        title: s.title.trim() || (s.sport ?? "Session"),
        kind: (s.sport ? KIND_BY_PLAN_SPORT[s.sport] : undefined) ?? "other",
        verdict: s.verdict,
        outcome: s.ignored ? "Ignored" : outcomeLine(s),
        target:
          !s.ignored && s.verdict === "upcoming" && s.planned_min_m !== null
            ? formatDistance(s.planned_min_m)
            : "",
        optional: s.optional,
      })),
    };
  });
}

/** The Monday of the week before the one starting `start`. */
export function previousWeekStart(start: string): string {
  return addDays(start, -7);
}

const RUN_WORD: Readonly<Record<string, string>> = { long: "long run", easy: "easy run" };

/**
 * What the published plan calls for today, next to the club's session name: "Higdon
 * Novice 1 asks for 6.4 km, easy run". Only a named plan has a voice of its own; a bare
 * calendar already is the session name. Past tense once the session has an outcome, and
 * running only, since the plan's distances are running distances.
 */
export function planCallLine(
  plan: { kind: "named" | "calendar"; name: string } | null | undefined,
  today: readonly PlanSession[],
): string | null {
  if (!plan || plan.kind !== "named") return null;
  const runs = today.filter(
    (s) => s.sport === "running" && !s.optional && !s.ignored && s.planned_min_m !== null,
  );
  if (runs.length === 0) return null;
  const parts = runs.map((s) => {
    const km = formatDistance(s.planned_min_m ?? 0);
    const word = (s.kind ? RUN_WORD[s.kind] : undefined) ?? "run";
    return `${km}, ${word}`;
  });
  const asked = runs.every((s) => s.verdict !== "upcoming") ? "asked" : "asks";
  return `${plan.name} ${asked} for ${parts.join(" and ")}`;
}

export interface Headline {
  /** What the big line says: today's session, or what comes next, or that there is none. */
  title: string;
  /** Empty on a day with a session, since the date above says it is today; "Rest day · next, Tue" otherwise. */
  label: string;
}

/**
 * Today's one line. A session still to do leads; once everything asked of today has an
 * outcome it says what became of it ("Done · 10.2 km", "Short · 5.0 km of 9.7 km"); a day
 * with nothing says rest and points at the next session.
 */
export function headline(
  today: readonly DaySession[],
  next: { weekday: string; title: string } | null,
): Headline {
  const counted = today.filter((s) => !s.optional);
  const pending = counted.find((s) => s.verdict === "upcoming");
  if (pending) return { label: "", title: pending.title };
  if (counted.length === 1 && counted[0]) {
    // What became of it, not what it was: the session's name is the small line above.
    return { label: counted[0].title, title: counted[0].outcome || "Done" };
  }
  if (counted.length > 1) {
    return { label: "", title: counted.map((s) => s.outcome || "Done").join(" · ") };
  }
  if (next) return { label: `Rest day · next, ${next.weekday}`, title: next.title };
  return { label: "", title: "Rest day" };
}

export interface SleepNight {
  day: string;
  hours: number | null;
}

/** The last `count` nights, oldest first; a night with no recording keeps its place. */
export function sleepNights(rows: readonly DailyRow[], count = 7): SleepNight[] {
  return rows.slice(-count).map((r) => ({
    day: r.day,
    hours: r.total_sleep_s === null ? null : r.total_sleep_s / 3600,
  }));
}

/** How many of the nights have a recording at all. Garmin leaves some out. */
export function recordedNights(nights: readonly SleepNight[]): number {
  return nights.filter((n) => n.hours !== null).length;
}

/** Mean of the nights that were recorded, or null when none were. */
export function sleepAverage(nights: readonly SleepNight[]): number | null {
  const recorded = nights.flatMap((n) => (n.hours === null ? [] : [n.hours]));
  if (recorded.length === 0) return null;
  return recorded.reduce((a, b) => a + b, 0) / recorded.length;
}

/** Bar heights as a share of the tallest night, with a floor so a short one still shows. */
export function sleepBarHeights(nights: readonly SleepNight[]): (number | null)[] {
  const tallest = Math.max(8, ...nights.map((n) => n.hours ?? 0));
  return nights.map((n) =>
    n.hours === null ? null : Math.max(8, Math.round((n.hours / tallest) * 100)),
  );
}

/**
 * The weeks worth charting beside today: some behind it, which is the progress so far,
 * and a couple ahead for what is asked next. The series runs to race week, so taking its
 * tail would draw nothing but the future.
 */
export function weeksAround<T extends { start: string }>(
  weeks: readonly T[],
  thisStart: string,
  before = 6,
  after = 2,
): T[] {
  const at = weeks.findIndex((w) => w.start >= thisStart);
  const centre = at === -1 ? weeks.length : at;
  return weeks.slice(Math.max(0, centre - before), centre + after + 1);
}

/**
 * A day in one line for the compact week: what became of it, in words. Several sessions
 * with the same fate are counted ("Missed, 2 sessions"); a mixed day leads with its worst
 * and says how many more there were.
 */
export function daySummary(day: DayView): string {
  if (day.sessions.length === 0) return "Rest";
  const resolved = day.sessions.filter((s) => s.outcome !== "");
  if (resolved.length === 0) return "To come";
  const rank: Record<string, number> = { missed: 0, short: 1, "rest-broken": 1, done: 2 };
  const worst = [...resolved].sort((a, b) => (rank[a.verdict] ?? 3) - (rank[b.verdict] ?? 3))[0];
  if (!worst) return "To come";
  if (resolved.length === 1) return worst.outcome;
  const same = resolved.every((s) => s.verdict === worst.verdict);
  const word = worst.outcome.split(" · ")[0] ?? worst.outcome;
  return same ? `${word}, ${resolved.length} sessions` : `${worst.outcome} +${resolved.length - 1}`;
}
