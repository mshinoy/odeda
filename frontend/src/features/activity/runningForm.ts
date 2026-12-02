// What a watch that records running power and form says about one run, as the tiles the
// page shows. Pure, so what is shown and what is left out can be tested: a tile appears
// only when the watch recorded the measure (a Forerunner leaves them all out).
import type { RunningForm } from "@/api/adapters";
import { formatDuration } from "@/lib/format";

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
    tiles.push({ key: "stride", label: "Stride", value: `${(r.strideCm / 100).toFixed(2)} m`, note: null });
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
