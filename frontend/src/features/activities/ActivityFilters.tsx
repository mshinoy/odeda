import { X } from "lucide-react";
import { DateMenu, MoreMenu, TypeMenu } from "@/features/activities/FilterMenus";
import { rangeLabel } from "@/features/activities/datePresets";
import type { FilterPatch, ListState } from "@/features/activities/listState";
import { SearchInput } from "@/features/activities/SearchInput";
import { activityTypeLabel } from "@/lib/activityKind";

interface ActivityFiltersProps {
  state: ListState;
  types: string[];
  onChange: (patch: FilterPatch) => void;
  /** The search commits separately: it replaces the history entry instead of adding one. */
  onSearch: (q: string) => void;
  /** Every filter off, the sort kept. */
  onClear: () => void;
}

function Chip({ label, onRemove }: { label: string; onRemove: () => void }) {
  return (
    <span className="bg-muted text-foreground inline-flex items-center gap-1 rounded-full py-0.5 pr-1 pl-2.5 text-xs">
      {label}
      <button
        type="button"
        aria-label={`Remove ${label}`}
        className="hover:bg-background focus-visible:ring-ring rounded-full p-0.5 focus-visible:ring-2 focus-visible:outline-none"
        onClick={onRemove}
      >
        <X className="size-3" aria-hidden />
      </button>
    </span>
  );
}

/** Search, type, dates and the rare filters in one row, with what is on shown as chips below. */
export function ActivityFilters({
  state,
  types,
  onChange,
  onSearch,
  onClear,
}: ActivityFiltersProps) {
  const today = new Date();
  const dated = state.start !== null || state.end !== null;
  const candidates = [
    state.type && {
      key: "type",
      label: activityTypeLabel(state.type),
      remove: () => onChange({ type: null }),
    },
    dated && {
      key: "dates",
      label: rangeLabel({ start: state.start, end: state.end }, today),
      remove: () => onChange({ start: null, end: null }),
    },
    state.race && { key: "race", label: "Races", remove: () => onChange({ race: false }) },
    state.edited && { key: "edited", label: "Edited", remove: () => onChange({ edited: false }) },
  ];
  const chips = candidates.flatMap((chip) => (chip ? [chip] : []));

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <SearchInput value={state.q} onCommit={onSearch} className="min-w-44 flex-1" />
        <TypeMenu types={types} value={state.type} onChange={(type) => onChange({ type })} />
        <DateMenu start={state.start} end={state.end} onChange={onChange} />
        <MoreMenu race={state.race} edited={state.edited} onChange={onChange} />
      </div>
      {chips.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          {chips.map((chip) => (
            <Chip key={chip.key} label={chip.label} onRemove={chip.remove} />
          ))}
          <button
            type="button"
            className="text-muted-foreground hover:text-foreground ml-1 text-xs underline-offset-2 hover:underline"
            onClick={onClear}
          >
            Clear all
          </button>
        </div>
      )}
    </div>
  );
}
