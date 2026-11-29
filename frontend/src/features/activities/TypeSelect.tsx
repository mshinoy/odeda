import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { activityTypeLabel } from "@/lib/activityKind";

interface TypeSelectProps {
  /** Every type in the database, most common first (from the API). */
  types: string[];
  value: string | null;
  onChange: (type: string | null) => void;
}

const ALL = "__all__";

/** What you did, as chips: all types, or one. Most common first, wrapping on a narrow panel. */
export function TypeSelect({ types, value, onChange }: TypeSelectProps) {
  // A type from the URL stays visible even before the list of types has loaded.
  const options = value && !types.includes(value) ? [value, ...types] : types;

  return (
    <ToggleGroup
      type="single"
      size="sm"
      className="flex-wrap justify-start"
      value={value ?? ALL}
      aria-label="Type"
      onValueChange={(next) => {
        // Radix sends "" when the lit chip is pressed again; that is "all types".
        onChange(next === "" || next === ALL ? null : next);
      }}
    >
      <ToggleGroupItem value={ALL} className="px-3 text-xs">
        All types
      </ToggleGroupItem>
      {options.map((type) => (
        <ToggleGroupItem key={type} value={type} className="px-3 text-xs">
          {activityTypeLabel(type)}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}
