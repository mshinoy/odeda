import type { WeatherEffect } from "@/api/queries/useWeatherEffect";
import { heatAnswer } from "@/features/trends/heatView";
import {
  formatDecimal,
  formatInteger,
  formatKm,
  formatPace,
  formatTemperatureBand,
  MISSING,
} from "@/lib/format";

/**
 * Heat and your pace: the answer in a sentence, the plain medians by temperature band under
 * it, and the caveat in small print, because this is a regression across runs and not an
 * experiment. Says what is missing when there is not enough to claim anything.
 */
export function HeatPanel({ effect }: { effect: WeatherEffect }) {
  const answer = heatAnswer(effect);
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <p className="text-lg font-semibold">{answer.headline}</p>
        {answer.example && <p className="text-ink-secondary text-sm">{answer.example}</p>}
        {answer.heartRate && <p className="text-ink-secondary text-sm">{answer.heartRate}</p>}
      </div>

      <table className="w-full text-sm">
        <thead className="text-muted-foreground text-left text-xs">
          <tr>
            <th className="py-1 font-normal">Temperature</th>
            <th className="py-1 text-right font-normal">Runs</th>
            <th className="py-1 text-right font-normal">Median pace</th>
            <th className="py-1 text-right font-normal">Median heart rate</th>
          </tr>
        </thead>
        <tbody>
          {effect.bands.map((band) => (
            <tr key={band.label} className="border-t">
              <td className="py-1.5">{formatTemperatureBand(band.lo_c, band.hi_c)}</td>
              <td className="py-1.5 text-right tabular-nums">{formatInteger(band.n)}</td>
              <td className="py-1.5 text-right tabular-nums">
                {band.median_pace_s_per_km === null
                  ? MISSING
                  : formatPace(band.median_pace_s_per_km)}
              </td>
              <td className="py-1.5 text-right tabular-nums">
                {band.median_hr === null ? MISSING : formatDecimal(band.median_hr, 0)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <p className="text-muted-foreground text-xs">
        From {formatInteger(effect.runs_used)} runs of {formatKm(3, 0)} or more with the weather
        looked up. {effect.caveats.join(" ")}
      </p>
    </div>
  );
}
