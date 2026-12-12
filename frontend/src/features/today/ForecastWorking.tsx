import type { RaceForecast } from "@/api/queries/usePlan";
import { InfoPopover } from "@/components/InfoPopover";
import { adjustmentNote } from "@/features/status/forecast";
import { distanceUnit, formatDuration, formatKm, kmValue } from "@/lib/format";

/**
 * How the finish range and the race-morning form were worked out, in a popup: the answer
 * is on the card, and the working is one click away for whoever wants to check it.
 */
export function ForecastWorking({ forecast }: { forecast: RaceForecast }) {
  const { form, time } = forecast;
  if (!form && !time) return null;
  const note = time ? adjustmentNote(time) : null;

  return (
    <InfoPopover
      title="How this is worked out"
      trigger={{ kind: "link", label: "How this is worked out" }}
    >
      {form && <p>{form.verdict.text}</p>}
      {time && (
        <>
          <p>
            Projected from {time.sources.length === 1 ? "one effort" : "your recent efforts"}:{" "}
            {time.sources
              .map((s) => `${s.label ?? ""} ${formatDuration(s.seconds)}`.trim())
              .join(", ")}
            . Unadjusted {formatDuration(time.raw.fast)} – {formatDuration(time.raw.slow)}.
            {time.widened ? " The range is widened by the exponent band." : ""}
          </p>
          {note && <p>{note}</p>}
        </>
      )}
      {form && (
        <p>
          {formatKm(form.planned_km_remaining, 0)} still planned, priced at{" "}
          {(form.load_per_km / kmValue(1)).toFixed(1)} load per {distanceUnit()}
          {form.km_done_pct !== null
            ? `, the likely line at your recent ${Math.round(form.km_done_pct)}% of the plan's ${distanceUnit() === "mi" ? "miles" : "kilometres"}`
            : ""}
          .
        </p>
      )}
      {[...(time?.caveats ?? []), ...(form?.caveats ?? [])].map((c) => (
        <p key={c} className="text-muted-foreground">
          {c}
        </p>
      ))}
    </InfoPopover>
  );
}
