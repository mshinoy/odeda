import { Input } from "@/components/ui/input";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import {
  activePreset,
  customStart,
  PRESETS,
  presetRange,
  type PresetId,
} from "@/features/activities/datePresets";

interface DateRangeFieldsProps {
  /** YYYY-MM-DD, or null for no bound. */
  start: string | null;
  end: string | null;
  onChange: (range: { start: string | null; end: string | null }) => void;
  /** What "All time" means here, when the page's default is the stored range, not no bound. */
  allTime?: { start: string | null; end: string | null };
}

/**
 * The common windows as chips, and a custom range that opens already holding dates.
 * Both bounds are inclusive; clearing a custom field removes that bound.
 */
export function DateRangeFields({ start, end, onChange, allTime }: DateRangeFieldsProps) {
  const today = new Date();
  const active = activePreset({ start, end }, today, allTime);

  const choose = (id: PresetId) => {
    if (id === "custom") onChange(active === "custom" ? { start, end } : customStart(today));
    else onChange(id === "all" && allTime ? allTime : presetRange(id, today));
  };

  return (
    <div className="flex flex-col gap-2">
      <ToggleGroup
        type="single"
        size="sm"
        className="flex-wrap justify-start"
        value={active}
        aria-label="Dates"
        onValueChange={(next) => {
          // Pressing the lit chip again sends "": keep the range rather than clear it.
          if (next) choose(next as PresetId);
        }}
      >
        {PRESETS.map((p) => (
          <ToggleGroupItem key={p.id} value={p.id} className="px-3 text-xs">
            {p.label}
          </ToggleGroupItem>
        ))}
        <ToggleGroupItem value="custom" className="px-3 text-xs">
          Custom
        </ToggleGroupItem>
      </ToggleGroup>
      {active === "custom" && (
        <div className="flex items-center gap-2">
          <Input
            type="date"
            aria-label="From"
            value={start ?? ""}
            max={end ?? undefined}
            onChange={(event) => onChange({ start: event.target.value || null, end })}
            className="w-auto"
          />
          <span className="text-muted-foreground" aria-hidden>
            →
          </span>
          <Input
            type="date"
            aria-label="To"
            value={end ?? ""}
            min={start ?? undefined}
            onChange={(event) => onChange({ start, end: event.target.value || null })}
            className="w-auto"
          />
        </div>
      )}
    </div>
  );
}
