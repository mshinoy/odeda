// Garmin's numbers beside Odeda's, as the rows the Garmin tab shows. Pure, so what is said
// about a gap between the two can be tested. Neither side is called right: the rows state
// both and how far apart they are.
import type { GarminScores } from "@/api/queries/useGarminScores";
import { formatDuration } from "@/lib/format";

/** "AEROBIC_HIGH_SHORTAGE" -> "Aerobic high shortage". */
export function humanize(code: string | number | null | undefined): string | null {
  if (typeof code !== "string" || code === "") return null;
  const text = code.toLowerCase().replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Minutes as "19 h 29 min" or "45 min". */
export function recovery(minutes: number | null | undefined): string | null {
  if (minutes === null || minutes === undefined) return null;
  const m = Math.round(minutes);
  return m >= 60 ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min` : `${m} min`;
}

export interface RaceRow {
  label: string;
  garmin: string;
  /** How Garmin's prediction moved since its first we hold: "1:13 slower since 1 Sep". */
  moved: string | null;
  yourBest: string | null;
  /** Garmin's prediction against your best, when both exist: "Garmin is 10:31 faster". */
  gap: string | null;
}

export function raceRows(v: GarminScores, formatDay: (iso: string) => string): RaceRow[] {
  return v.races.map((r) => {
    const delta = r.garmin_s - r.garmin_first_s;
    const moved =
      r.garmin_first_day === r.garmin_day || Math.abs(delta) < 5
        ? null
        : `${formatDuration(Math.abs(delta))} ${delta > 0 ? "slower" : "faster"} since ${formatDay(r.garmin_first_day)}`;
    const gapS = r.your_best_s === null ? null : r.your_best_s - r.garmin_s;
    return {
      label: r.label,
      garmin: formatDuration(r.garmin_s),
      moved,
      yourBest: r.your_best_s === null ? null : formatDuration(r.your_best_s),
      gap:
        gapS === null || Math.abs(gapS) < 5
          ? null
          : `Garmin is ${formatDuration(Math.abs(gapS))} ${gapS > 0 ? "faster" : "slower"} than your best`,
    };
  });
}

export interface BalanceRow {
  label: string;
  value: number;
  min: number;
  max: number;
  /** 0-100 position of the value on a bar that runs from 0 to just past the target's top. */
  valuePct: number;
  targetFromPct: number;
  targetToPct: number;
  state: "below" | "in" | "above";
}

const BAR_HEADROOM = 1.25;

export function balanceRows(lb: GarminScores["load_balance"]): BalanceRow[] {
  if (!lb) return [];
  const parts = [
    ["Aerobic, low intensity", "load_aero_low"],
    ["Aerobic, high intensity", "load_aero_high"],
    ["Anaerobic", "load_anaerobic"],
  ] as const;
  const rows: BalanceRow[] = [];
  for (const [label, key] of parts) {
    const value = lb[key];
    const min = lb[`${key}_min`];
    const max = lb[`${key}_max`];
    if (typeof value !== "number" || typeof min !== "number" || typeof max !== "number") continue;
    const top = Math.max(max, value) * BAR_HEADROOM;
    const pct = (n: number) => Math.max(0, Math.min(100, (n / top) * 100));
    rows.push({
      label,
      value,
      min,
      max,
      valuePct: pct(value),
      targetFromPct: pct(min),
      targetToPct: pct(max),
      state: value < min ? "below" : value > max ? "above" : "in",
    });
  }
  return rows;
}

export interface Reading {
  label: string;
  value: string;
  day: string;
}

const num = (v: number | string | undefined): number | null => (typeof v === "number" ? v : null);

/** The single readings Garmin gave, each with the day it came from. */
export function readings(v: GarminScores): Reading[] {
  const out: Reading[] = [];
  const add = (key: string, label: string, fmt: (n: number) => string) => {
    const r = v.latest[key];
    const n = r ? num(r.value) : null;
    if (r && n !== null) out.push({ label, value: fmt(n), day: r.day });
  };
  add("endurance_score", "Endurance score", (n) => Math.round(n).toLocaleString("en"));
  add("ftp_run_w", "Running threshold power", (n) => `${Math.round(n)} W`);
  add("lthr_bpm", "Lactate threshold heart rate", (n) => `${Math.round(n)} bpm`);
  add("heat_accl_pct", "Heat acclimation", (n) => `${Math.round(n)} %`);
  add("fitness_age", "Fitness age", (n) => `${n.toFixed(1)} years`);
  const impact = num(v.latest.impact_load?.value);
  const tol = num(v.latest.tolerance_load?.value);
  if (impact !== null && tol !== null && v.latest.impact_load) {
    out.push({
      label: "Running impact this week",
      value: `${Math.round(impact).toLocaleString("en")} of ${Math.round(tol).toLocaleString("en")}`,
      day: v.latest.impact_load.day,
    });
  }
  return out;
}

export interface FactorLine {
  label: string;
  pct: number;
}

/** The readiness factors Garmin weighed (those that were given a share). */
export function factors(r: GarminScores["readiness"]): FactorLine[] {
  if (!r) return [];
  const all: [string, string][] = [
    ["Recovery time", "readiness_recovery_pct"],
    ["Acute load", "readiness_acwr_pct"],
    ["Sleep", "readiness_sleep_pct"],
    ["HRV", "readiness_hrv_pct"],
    ["Stress", "readiness_stress_pct"],
  ];
  return all.flatMap(([label, key]) => {
    const pct = r[key];
    return typeof pct === "number" && pct > 0 ? [{ label, pct: Math.round(pct) }] : [];
  });
}
