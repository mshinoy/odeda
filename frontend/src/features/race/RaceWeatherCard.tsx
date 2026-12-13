import { useRaceWeather } from "@/api/queries/useRaceWeather";
import { SectionCard } from "@/components/SectionCard";
import { weatherView } from "@/features/race/weatherView";

/**
 * Race morning's weather and what it costs on the finish time, set apart from the finish
 * range (it never changes the range). Typical for the date until the forecast reaches the race.
 */
export function RaceWeatherCard() {
  const { data } = useRaceWeather();
  const view = data ? weatherView(data) : null;
  if (!data || !view) return null;
  return (
    <SectionCard
      title="Race-morning weather"
      question="What will it be like at the start, and does it cost me time?"
    >
      <div className="flex flex-col gap-1">
        <span className="text-stat font-semibold tracking-tight">{view.conditions}</span>
        <span className="text-ink-secondary text-sm">{view.air}</span>
        <span className="text-sm font-medium">{view.cost}</span>
        <span className="text-muted-foreground text-xs">
          {view.label}
          {view.source ? ` · ${view.source}` : ""}
          {data.window ? ` · ${data.window}` : ""}
        </span>
        {data.notes.map((note) => (
          <span key={note} className="text-muted-foreground text-xs">
            {note}
          </span>
        ))}
      </div>
    </SectionCard>
  );
}
