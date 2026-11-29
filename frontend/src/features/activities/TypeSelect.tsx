import { useState } from "react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { splitTypes } from "@/features/activities/typeChips";
import { activityTypeLabel } from "@/lib/activityKind";

interface TypeSelectProps {
  /** Every type in the database, most common first (from the API). */
  types: string[];
  value: string | null;
  onChange: (type: string | null) => void;
}

const ALL = "__all__";

/**
 * What you did, as chips: all types, the most common few, and the rest behind More. A
 * chosen type is always on show. Wraps on a narrow panel, which is why the list is short.
 */
export function TypeSelect({ types, value, onChange }: TypeSelectProps) {
  const { shown, more } = splitTypes(types, value);
  const [open, setOpen] = useState(false);

  return (
    <div className="flex flex-wrap items-center gap-1">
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
        {shown.map((type) => (
          <ToggleGroupItem key={type} value={type} className="px-3 text-xs">
            {activityTypeLabel(type)}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      {more.length > 0 && (
        <Popover open={open} onOpenChange={setOpen}>
          <PopoverTrigger className="text-muted-foreground hover:text-foreground focus-visible:ring-ring rounded-lg px-2 py-1 text-xs focus-visible:ring-2 focus-visible:outline-none">
            More ({more.length})
          </PopoverTrigger>
          <PopoverContent className="flex w-auto max-w-64 flex-col gap-1 p-2">
            {more.map((type) => (
              <button
                key={type}
                type="button"
                className="hover:bg-muted rounded-md px-3 py-1.5 text-left text-sm"
                onClick={() => {
                  onChange(type);
                  setOpen(false);
                }}
              >
                {activityTypeLabel(type)}
              </button>
            ))}
          </PopoverContent>
        </Popover>
      )}
    </div>
  );
}
