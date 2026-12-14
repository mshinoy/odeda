// Garmin's heart-rate zone setup: how the five zones are cut, and which zone a heart rate is in.
// Heart rates stay in bpm; text goes through the format layer.
import { formatHeartRate, formatInteger } from "@/lib/format";

/** The zone setup in force for an activity (or now), floors in bpm, zone 1 first. */
export interface ZoneSetup {
  /** Each zone's lowest bpm: five values, rising. */
  floors: [number, number, number, number, number];
  maxHr: number | null;
  restingHr: number | null;
  thresholdHr: number | null;
  /** "HR_RESERVE", "PERCENT_MAX_HR", "LACTATE_THRESHOLD" … as Garmin names it. */
  method: string | null;
  restingAuto: boolean | null;
  /** The day Odeda first saw this setup. */
  sinceDay: string;
  /** True when the activity predates the oldest setup held, so it is only presumed. */
  assumed: boolean;
}

export interface ZoneBand {
  zone: number;
  /** Lowest bpm of the zone. */
  from: number;
  /** Highest bpm, or null for zone 5 when the max is unknown. */
  to: number | null;
}

interface SetupFields {
  zone1_floor: number | null;
  zone2_floor: number | null;
  zone3_floor: number | null;
  zone4_floor: number | null;
  zone5_floor: number | null;
  max_hr: number | null;
  resting_hr: number | null;
  lthr_bpm: number | null;
  method: string | null;
  resting_auto: number | null;
  since_day: string;
  assumed?: boolean;
}

/** The setup from the API's row, or null when a floor is missing or the floors do not rise. */
export function toZoneSetup(row: SetupFields | null | undefined): ZoneSetup | null {
  if (!row) return null;
  const f = [row.zone1_floor, row.zone2_floor, row.zone3_floor, row.zone4_floor, row.zone5_floor];
  if (!f.every((v): v is number => typeof v === "number" && Number.isFinite(v))) return null;
  if (f.some((v, i) => i > 0 && v <= (f[i - 1] as number))) return null;
  return {
    floors: [f[0], f[1], f[2], f[3], f[4]] as ZoneSetup["floors"],
    maxHr: row.max_hr,
    restingHr: row.resting_hr,
    thresholdHr: row.lthr_bpm,
    method: row.method,
    restingAuto: row.resting_auto === null ? null : row.resting_auto !== 0,
    sinceDay: row.since_day,
    assumed: row.assumed ?? false,
  };
}

/**
 * The zone a heart rate is in: 1-5, or 0 below zone 1's floor. A zone runs from its floor up
 * to the next floor, so 160 bpm against floors 121/134/148/161/175 is zone 3.
 */
export function zoneOf(floors: ZoneSetup["floors"], bpm: number): number {
  let zone = 0;
  floors.forEach((floor, i) => {
    if (bpm >= floor) zone = i + 1;
  });
  return zone;
}

/** The five zones as bpm ranges; zone 5 ends at the max heart rate. */
export function zoneBands(setup: ZoneSetup): ZoneBand[] {
  return setup.floors.map((from, i) => ({
    zone: i + 1,
    from,
    // The next floor starts the next zone, so a zone's own top is one bpm under it.
    to: i < 4 ? (setup.floors[i + 1] as number) - 1 : setup.maxHr,
  }));
}

/** "148–160 bpm", or "175+ bpm" when the top is unknown. */
export function formatBand(band: ZoneBand): string {
  if (band.to === null) return `${formatInteger(band.from)}+ bpm`;
  return `${formatInteger(band.from)}–${formatHeartRate(band.to)}`;
}

const METHODS: Record<string, string> = {
  HR_RESERVE: "Heart rate reserve",
  PERCENT_MAX_HR: "Percent of max heart rate",
  LACTATE_THRESHOLD: "Lactate threshold",
};

/** Garmin's method name in words. */
export function methodLabel(method: string | null): string {
  if (!method) return "Unknown method";
  const known = METHODS[method];
  if (known) return known;
  const words = method.toLowerCase().replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** One line on how the zones were cut: "Heart rate reserve · max 188 bpm · resting 53 bpm (fixed)". */
export function setupSummary(setup: ZoneSetup): string {
  const parts = [methodLabel(setup.method)];
  if (setup.maxHr !== null) parts.push(`max ${formatHeartRate(setup.maxHr)}`);
  if (setup.restingHr !== null) {
    const auto =
      setup.restingAuto === null ? "" : setup.restingAuto ? " (auto-updates)" : " (fixed)";
    parts.push(`resting ${formatHeartRate(setup.restingHr)}${auto}`);
  }
  if (setup.thresholdHr !== null) parts.push(`threshold ${formatHeartRate(setup.thresholdHr)}`);
  return parts.join(" · ");
}

export interface SetupChange {
  /** The day Odeda first saw the setup. */
  sinceDay: string;
  thresholdHr: number | null;
  /** How the threshold moved against the setup before: "+3 bpm", "−2 bpm", "no change", or null for the first. */
  moved: string | null;
  /** The floors as text: "121 / 134 / 148 / 161 / 175". */
  floors: string;
  method: string;
}

/** The setups newest first, each saying how the threshold moved. `rows` come oldest first. */
export function setupChanges(
  rows: readonly (SetupFields & { lthr_change?: number | null })[],
): SetupChange[] {
  return rows
    .map((row, i) => {
      const setup = toZoneSetup(row);
      if (!setup) return null;
      const change = row.lthr_change;
      let moved: string | null = null;
      if (i > 0) {
        moved =
          change === null || change === undefined
            ? "threshold unknown"
            : change === 0
              ? "threshold unchanged"
              : `threshold ${change > 0 ? "+" : "−"}${formatInteger(Math.abs(change))} bpm`;
      }
      return {
        sinceDay: setup.sinceDay,
        thresholdHr: setup.thresholdHr,
        moved,
        floors: setup.floors.map((f) => formatInteger(f)).join(" / "),
        method: methodLabel(setup.method),
      };
    })
    .filter((c): c is SetupChange => c !== null)
    .reverse();
}
