// What the page says about heat and pace, in one testable place. The numbers come from
// `/api/weather/effect`; nothing here is arithmetic beyond the plain cost at a temperature.
import type { WeatherEffect } from "@/api/queries/useWeatherEffect";
import {
  formatDecimal,
  formatPace,
  paceUnit,
  paceValue,
  temperatureDelta,
  temperatureUnit,
  temperatureValue,
} from "@/lib/format";

/** "3 s/km" or "5 s/mi": a pace change, whichever unit is on. */
function paceChange(secondsPerKm: number, digits = 0): string {
  return `${formatDecimal(paceValue(secondsPerKm), digits)} s${paceUnit()}`;
}

/** A degree of the unit on screen, "°C" or "°F". */
const degree = () => temperatureUnit();

/** A per-°C rate as the rate per degree of the unit on screen: 1.8 per °C is 1 per °F. */
const perDegree = (perCelsius: number) => perCelsius / temperatureDelta(1);

/** A whole temperature in Celsius as the display unit, rounded: 32 → "90". */
const shownTemp = (celsius: number) => Math.round(temperatureValue(celsius));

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
        ? `Your heart rate barely changes with the heat (${formatDecimal(perDegree(hr.slope), 2)} bpm per ${degree()}): you slow down to hold it.`
        : `Your heart rate changes ${formatDecimal(perDegree(hr.slope), 2)} bpm per ${degree()}.`;
  }
  return {
    headline:
      `Every ${degree()} above ${shownTemp(reference)} costs you about ` +
      `${paceChange(perDegree(slope.slope), 1)} (give or take ${formatDecimal(paceValue(perDegree(plusMinus)), 1)}).`,
    example: `At ${shownTemp(example)} ${degree()} that is about ${paceChange(cost)} slower than on a cool day.`,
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

/** "8:41 /km, 8:08 /km at 15 °C" (or per mile and °F). */
export function adjustedLine(a: { pace: number; adjusted: number; reference: number }): string {
  return `${formatPace(a.adjusted)} at ${shownTemp(a.reference)} ${degree()} (ran ${formatPace(a.pace)})`;
}
