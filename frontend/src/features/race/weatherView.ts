import type { RaceWeather } from "@/api/queries/useRaceWeather";
import { formatWind, formatTemperature, temperatureValue } from "@/lib/format";

export interface WeatherView {
  /** "18 °C, 15 to 21 on a cool or warm morning". */
  conditions: string;
  /** "dew point 10 °C · humidity 60% · wind 12 km/h". */
  air: string;
  /** "Typical for this date, not a forecast". */
  label: string;
  /** "From 105 mornings over 15 years", or the forecast's fetch time; null when none. */
  source: string | null;
  /** The cost, in a sentence: "Weather adds about 3 min on top." */
  cost: string;
  tone: "cost" | "none" | "held_back";
}

/** "about 3 min", "about 40 s": a cost is an estimate, so it is never given to the second. */
export function aboutDuration(seconds: number): string {
  if (seconds < 90) return `about ${Math.round(seconds / 5) * 5} s`;
  return `about ${Math.round(seconds / 60)} min`;
}

const deg = formatTemperature;

/** The weather and its cost as short lines; null when nothing is kept or there is no race. */
export function weatherView(w: RaceWeather): WeatherView | null {
  if (!w.weather || !w.cost || !w.mode || !w.label) return null;
  const t = w.weather;
  const spread =
    t.temp_low_c != null && t.temp_high_c != null
      ? `, ${Math.round(temperatureValue(t.temp_low_c))} to ${Math.round(temperatureValue(t.temp_high_c))} from a cool to a warm morning`
      : "";
  const air = [
    t.dew_point_c != null && `dew point ${deg(t.dew_point_c)}`,
    t.humidity_pct != null && `humidity ${Math.round(t.humidity_pct)}%`,
    t.wind_kmh != null && `wind ${formatWind(t.wind_kmh, 0)}`,
  ]
    .filter(Boolean)
    .join(" · ");
  const c = w.cost;
  let cost: string;
  if (c.state === "held_back") {
    cost = `No weather cost shown. ${c.reason ?? ""}`.trim();
  } else if (c.state === "none" || c.seconds == null || c.seconds < 15) {
    cost = "No heat cost expected.";
  } else {
    const warm =
      c.seconds_warm != null && c.seconds_warm - c.seconds >= 30
        ? `, up to ${aboutDuration(c.seconds_warm)} on a warm morning`
        : "";
    cost = `Weather adds ${aboutDuration(c.seconds)} on top${warm}.`;
  }
  const source =
    w.mode === "typical" && w.samples && w.years
      ? `From ${w.samples} mornings over ${w.years} years`
      : null;
  return {
    conditions: t.temp_c == null ? "" : `${deg(t.temp_c)}${spread}`,
    air,
    label: w.label,
    source,
    cost,
    tone: c.state === "cost" && c.seconds != null && c.seconds < 15 ? "none" : c.state,
  };
}
