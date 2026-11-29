// What the page says about heat and pace, in one testable place. The numbers come from
// `/api/weather/effect`; nothing here is arithmetic beyond the plain cost at a temperature.
import type { WeatherEffect } from "@/api/queries/useWeatherEffect";
import { formatDecimal, formatPace } from "@/lib/format";

/** Seconds per km lost at `temp`, against a cool day at `reference`; 0 at or below it. */
export function costAt(slope: number, temp: number, reference: number): number {
  return Math.max(0, temp - reference) * slope;
}

export interface HeatAnswer {
  /** The sentence the card opens with. */
  headline: string;
  /** What it means at a temperature the owner meets. */
  example: string | null;
  /** Heart rate, said plainly: it often does not rise because pace gives instead. */
  heartRate: string | null;
}

/** The headline answer, or the reason there is not one. */
export function heatAnswer(effect: WeatherEffect): HeatAnswer {
  const slope = effect.pace.temp;
  if (!slope.usable || slope.slope === null || slope.se === null || slope.slope <= 0) {
    return {
      headline: slope.reason ?? "Your runs do not show that heat slows you down.",
      example: null,
      heartRate: null,
    };
  }
  // Two standard errors is about a 95% range; said as "give or take" rather than a claim.
  const plusMinus = 2 * slope.se;
  const reference = effect.reference_c;
  const hot = Math.round(effect.temp_range_c?.[1] ?? 30);
  const example = Math.min(hot, 32);
  const cost = costAt(slope.slope, example, reference);

  const hr = effect.hr.temp;
  let heartRate: string | null = null;
  if (hr.usable && hr.slope !== null) {
    heartRate =
      Math.abs(hr.slope) < 0.3
        ? `Your heart rate barely changes with the heat (${formatDecimal(hr.slope, 2)} bpm per °C): you slow down to hold it.`
        : `Your heart rate changes ${formatDecimal(hr.slope, 2)} bpm per °C.`;
  }
  return {
    headline:
      `Every °C above ${reference.toFixed(0)} costs you about ${formatDecimal(slope.slope, 1)} s/km ` +
      `(give or take ${formatDecimal(plusMinus, 1)}).`,
    example: `At ${example} °C that is about ${Math.round(cost)} s/km slower than on a cool day.`,
    heartRate,
  };
}

/** What a run would have been on a cool day, if the effect is shown and the run is in it. */
export function adjustedFor(
  effect: WeatherEffect | undefined,
  activityId: string,
): { pace: number; adjusted: number; reference: number } | null {
  const run = effect?.adjusted.find((r) => r.activity_id === activityId);
  if (!effect || !run) return null;
  // A run at or below the reference is left as it was, so there is nothing to add.
  if (run.adjusted_pace_s_per_km >= run.pace_s_per_km) return null;
  return {
    pace: run.pace_s_per_km,
    adjusted: run.adjusted_pace_s_per_km,
    reference: effect.reference_c,
  };
}

/** "8:41 /km, 8:08 /km at 15 °C". */
export function adjustedLine(a: { pace: number; adjusted: number; reference: number }): string {
  return `${formatPace(a.adjusted)} at ${a.reference.toFixed(0)} °C (ran ${formatPace(a.pace)})`;
}
