// Garmin's run/walk stretches as the sentences and the strip the page shows. Pure, so what
// is claimed about a session can be tested: nothing here guesses what the athlete meant,
// it describes what the stretches were.
import type { RunWalkSummary } from "@/api/adapters";
import { formatMinSec, formatPace, formatPaceBare } from "@/lib/format";

const clock = (s: number) => formatMinSec(s);
const num = (v: number | null | undefined): v is number => v !== null && v !== undefined;

export interface StripSegment {
  kind: "run" | "walk";
  /** Share of the strip's width, percent. */
  widthPct: number;
  title: string;
}

/** Each stretch as a segment as wide as it lasted. */
export function strip(rw: RunWalkSummary): StripSegment[] {
  const total = rw.stretches.reduce((a, s) => a + s.seconds, 0);
  if (total <= 0) return [];
  return rw.stretches.map((s, i) => ({
    kind: s.kind,
    widthPct: (s.seconds / total) * 100,
    title: `${s.kind === "run" ? "Run" : "Walk"} ${Math.floor(i / 2) + 1}: ${clock(s.seconds)}${
      s.paceSPerKm ? ` at ${formatPace(s.paceSPerKm)}` : ""
    }${s.hr ? `, ${s.hr} bpm` : ""}`,
  }));
}

/** The headline: what was done and how even it was. */
export function headline(rw: RunWalkSummary): string {
  return `${rw.runs} runs of about ${clock(rw.medianRunS)} with ${rw.walks} walks of about ${clock(rw.medianWalkS)}. ${rw.runSharePct} % of the time was running.`;
}

/**
 * How even the stretches were, as facts. No verdict word: Garmin's detection can cut one
 * slow run into several short stretches, so "uneven" would blame the athlete for it.
 */
export function steadiness(rw: RunWalkSummary): string {
  return `${rw.runsNearTypicalPct} % of the runs and ${rw.walksNearTypicalPct} % of the walks were within a fifth of the usual length.`;
}

/** The first third of the run stretches against the last third, or null when it barely moved. */
export function driftLine(rw: RunWalkSummary): string | null {
  const [a, b] = rw.drift.runSeconds;
  const parts: string[] = [];
  if (num(a) && num(b) && Math.abs(b - a) / a >= 0.1) {
    parts.push(`run stretches went from ${clock(a)} to ${clock(b)}`);
  }
  const [pa, pb] = rw.drift.runPaceSPerKm;
  if (num(pa) && num(pb) && Math.abs(pb - pa) >= 10) {
    parts.push(`run pace from ${formatPaceBare(pa)} to ${formatPace(pb)}`);
  }
  const [ha, hb] = rw.drift.runHr;
  if (num(ha) && num(hb) && Math.abs(hb - ha) >= 4) {
    parts.push(`heart rate while running from ${Math.round(ha)} to ${Math.round(hb)}`);
  }
  if (parts.length === 0) return null;
  const sentence = parts.join(", ");
  return `First third against last: ${sentence}.`;
}

export interface Step {
  kind: "run" | "walk";
  /** Seconds from the start of the first stretch, and how long it lasted. */
  startS: number;
  seconds: number;
  title: string;
}

/** The stretches on a time axis, for the step chart. */
export function steps(rw: RunWalkSummary): Step[] {
  let at = 0;
  return strip(rw).map((seg, i) => {
    const s = rw.stretches[i];
    const step = { kind: seg.kind, startS: at, seconds: s?.seconds ?? 0, title: seg.title };
    at += s?.seconds ?? 0;
    return step;
  });
}

/** Total time spent running and walking, and the length of the whole session. */
export function totals(rw: RunWalkSummary): { runS: number; walkS: number; totalS: number } {
  let runS = 0;
  let walkS = 0;
  for (const s of rw.stretches) {
    if (s.kind === "run") runS += s.seconds;
    else walkS += s.seconds;
  }
  return { runS, walkS, totalS: runS + walkS };
}

/** "34:11", or "1:02:05" past an hour. */
export function duration(seconds: number): string {
  const t = Math.round(seconds);
  const h = Math.floor(t / 3600);
  const m = Math.floor((t % 3600) / 60);
  const sec = t % 60;
  const mm = h > 0 ? String(m).padStart(2, "0") : String(m);
  return `${h > 0 ? `${h}:` : ""}${mm}:${String(sec).padStart(2, "0")}`;
}
