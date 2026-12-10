// What a watch that records running power and form says about one run, as the tiles the
// page shows. Pure, so what is shown and what is left out can be tested: a tile appears
// only when the watch recorded the measure (a Forerunner leaves them all out).
import type { FormFadeItem, RunningForm } from "@/api/adapters";
import { distanceUnit, formatDuration, formatStride, kmValue } from "@/lib/format";

export interface FormTile {
  key: string;
  label: string;
  value: string;
  /** One line under the value; null when there is nothing to add. */
  note: string | null;
}

const has = (v: number | null | undefined): v is number => v !== null && v !== undefined;

/** "AEROBIC_BASE" -> "Aerobic base". */
export function teLabelText(label: string | null | undefined): string | null {
  if (!label) return null;
  const text = label.toLowerCase().replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function formTiles(r: RunningForm): FormTile[] {
  const tiles: FormTile[] = [];
  if (has(r.avgPowerW)) {
    const extra = [
      has(r.normPowerW) ? `normalized ${Math.round(r.normPowerW)}` : null,
      has(r.maxPowerW) ? `peak ${Math.round(r.maxPowerW)}` : null,
    ].filter((x): x is string => x !== null);
    tiles.push({
      key: "power",
      label: "Power",
      value: `${Math.round(r.avgPowerW)} W`,
      note: extra.length ? extra.join(" · ") : null,
    });
  }
  if (has(r.gctMs)) {
    tiles.push({
      key: "gct",
      label: "Ground contact",
      value: `${Math.round(r.gctMs)} ms`,
      note: null,
    });
  }
  if (has(r.vertOscCm)) {
    tiles.push({
      key: "bounce",
      label: "Bounce",
      value: `${r.vertOscCm.toFixed(1)} cm`,
      note: has(r.vertRatio) ? `${r.vertRatio.toFixed(1)} % of your stride` : null,
    });
  }
  if (has(r.strideCm)) {
    tiles.push({ key: "stride", label: "Stride", value: formatStride(r.strideCm), note: null });
  }
  if (has(r.staminaStartPct) && has(r.staminaEndPct)) {
    tiles.push({
      key: "stamina",
      label: "Stamina",
      value: `${Math.round(r.staminaStartPct)} → ${Math.round(r.staminaEndPct)} %`,
      note:
        has(r.staminaMinPct) && Math.round(r.staminaMinPct) < Math.round(r.staminaEndPct)
          ? `low point ${Math.round(r.staminaMinPct)} %`
          : null,
    });
  }
  if (has(r.trainingLoad)) {
    tiles.push({
      key: "load",
      label: "Garmin load",
      value: String(Math.round(r.trainingLoad)),
      note: teLabelText(r.teLabel),
    });
  }
  if (has(r.bbChange)) {
    tiles.push({
      key: "battery",
      label: "Body Battery",
      value: `${r.bbChange > 0 ? "+" : r.bbChange < 0 ? "−" : ""}${Math.abs(Math.round(r.bbChange))}`,
      note: r.bbChange < 0 ? "spent on this run" : null,
    });
  }
  return tiles;
}

export interface PowerZoneShare {
  zone: number;
  seconds: number;
  pct: number;
  label: string;
}

/** Time in Garmin's power zones as shares of the run, or null when not recorded. */
export function powerZoneShares(zones: readonly (number | null)[] | null | undefined): PowerZoneShare[] | null {
  if (!zones) return null;
  const secs = zones.map((z) => (has(z) && z > 0 ? z : 0));
  const total = secs.reduce((a, b) => a + b, 0);
  if (total <= 0) return null;
  return secs.map((seconds, i) => ({
    zone: i + 1,
    seconds,
    pct: (seconds / total) * 100,
    label: formatDuration(seconds),
  }));
}

/** Whether the run has anything worth a panel. */
export function hasForm(r: RunningForm | null | undefined): r is RunningForm {
  return !!r && (formTiles(r).length > 0 || powerZoneShares(r.powerZoneS) !== null);
}

export interface FadeLine {
  key: string;
  label: string;
  /** "270 → 281 ms". */
  value: string;
  /** "+4 %", "−2 %"; "no change" inside a percent. */
  change: string;
  /** Tone: the measure moved the costly way by enough to notice. */
  tone: "worse" | "better" | "steady";
}

// For these, a rise is the costly direction; for stride and power a fall is.
const RISE_IS_WORSE = new Set(["gct_ms", "vert_osc_cm", "vert_ratio"]);
const NOTICEABLE_PCT = 2;

function decimals(unit: string): number {
  return unit === "cm" || unit === "%" ? 1 : 0;
}

/** First half against second half, as lines; steady inside two percent. */
export function fadeLines(fade: readonly FormFadeItem[] | null | undefined): FadeLine[] {
  if (!fade) return [];
  return fade.map((f) => {
    const d = decimals(f.unit);
    const change = f.changePct;
    const steady = change === null || Math.abs(change) < NOTICEABLE_PCT;
    const rose = (change ?? 0) > 0;
    const worse = RISE_IS_WORSE.has(f.measure) ? rose : !rose;
    return {
      key: f.measure,
      label: f.label,
      value: `${f.firstHalf.toFixed(d)} → ${f.secondHalf.toFixed(d)} ${f.unit}`,
      change: steady
        ? "steady"
        : `${rose ? "+" : "−"}${Math.abs(Math.round(change ?? 0))} %`,
      tone: steady ? "steady" : worse ? "worse" : "better",
    };
  });
}

/** "3.9 kJ per km, 5 % less than your usual" or null until there is something to compare. */
export function economyLine(r: RunningForm): string | null {
  if (r.workKjPerKm == null) return null;
  const base = `${(r.workKjPerKm / kmValue(1)).toFixed(1)} kJ per ${distanceUnit()}`;
  const vs = r.workVsTypicalPct;
  if (vs == null) return `${base} (the first runs with power: nothing to compare with yet)`;
  if (Math.abs(vs) < 1) return `${base}, the same as your usual`;
  return `${base}, ${Math.abs(Math.round(vs))} % ${vs < 0 ? "less" : "more"} than your usual over ${r.workPeers ?? 0} runs`;
}
