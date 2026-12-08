import {
  Calendar,
  Check,
  ChevronDown,
  SlidersHorizontal,
  Activity as TypeIcon,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { cn } from "cn";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Switch } from "@/components/ui/switch";
import {
  activePreset,
  customStart,
  PRESETS,
  presetRange,
  rangeLabel,
  type PresetId,
  type Range,
} from "@/features/activities/datePresets";
import { activityTypeLabel } from "@/lib/activityKind";

const TRIGGER =
  "border-input bg-background hover:bg-muted focus-visible:ring-ring inline-flex h-9 items-center gap-2 rounded-lg border px-3 text-sm whitespace-nowrap focus-visible:ring-2 focus-visible:outline-none";

const ITEM =
  "hover:bg-muted flex w-full items-center justify-between gap-6 rounded-md px-3 py-1.5 text-left text-sm";

function MenuButton({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <PopoverTrigger className={TRIGGER}>
      <span className="text-muted-foreground" aria-hidden>
        {icon}
      </span>
      {children}
      <ChevronDown className="text-muted-foreground size-4" aria-hidden />
    </PopoverTrigger>
  );
}

interface TypeMenuProps {
  /** Every type in the database, most common first (from the API). */
  types: string[];
  value: string | null;
  onChange: (type: string | null) => void;
}

/** What you did, as one dropdown: every type, with a tick on the chosen one. */
export function TypeMenu({ types, value, onChange }: TypeMenuProps) {
  const [open, setOpen] = useState(false);
  // A type from the URL stays listed before the list of types has loaded.
  const all = value && !types.includes(value) ? [value, ...types] : types;
  const pick = (type: string | null) => {
    onChange(type);
    setOpen(false);
  };
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <MenuButton icon={<TypeIcon className="size-4" />}>
        {value ? activityTypeLabel(value) : "All types"}
      </MenuButton>
      <PopoverContent className="flex w-auto min-w-48 flex-col gap-0.5 p-2">
        <button type="button" className={ITEM} onClick={() => pick(null)}>
          All types
          {value === null && <Check className="size-4" aria-hidden />}
        </button>
        {all.map((type) => (
          <button key={type} type="button" className={ITEM} onClick={() => pick(type)}>
            {activityTypeLabel(type)}
            {value === type && <Check className="size-4" aria-hidden />}
          </button>
        ))}
      </PopoverContent>
    </Popover>
  );
}

interface DateMenuProps extends Range {
  onChange: (range: Range) => void;
}

/** The common windows in a list, and a custom range that opens already holding dates. */
export function DateMenu({ start, end, onChange }: DateMenuProps) {
  const today = new Date();
  const active = activePreset({ start, end }, today);
  const choose = (id: PresetId) =>
    onChange(id === "custom" ? customStart(today) : presetRange(id, today));
  return (
    <Popover>
      <MenuButton icon={<Calendar className="size-4" />}>
        {rangeLabel({ start, end }, today)}
      </MenuButton>
      <PopoverContent className="flex w-auto min-w-56 flex-col gap-0.5 p-2">
        {PRESETS.map((p) => (
          <button key={p.id} type="button" className={ITEM} onClick={() => choose(p.id)}>
            {p.label}
            {active === p.id && <Check className="size-4" aria-hidden />}
          </button>
        ))}
        <button
          type="button"
          className={ITEM}
          onClick={() => active !== "custom" && choose("custom")}
        >
          Custom range
          {active === "custom" && <Check className="size-4" aria-hidden />}
        </button>
        {active === "custom" && (
          <div className="flex flex-col gap-2 px-3 pt-2 pb-1">
            <Input
              type="date"
              aria-label="From"
              value={start ?? ""}
              max={end ?? undefined}
              onChange={(event) => onChange({ start: event.target.value || null, end })}
            />
            <Input
              type="date"
              aria-label="To"
              value={end ?? ""}
              min={start ?? undefined}
              onChange={(event) => onChange({ start, end: event.target.value || null })}
            />
          </div>
        )}
      </PopoverContent>
    </Popover>
  );
}

interface MoreMenuProps {
  race: boolean;
  edited: boolean;
  onChange: (patch: { race?: boolean; edited?: boolean }) => void;
}

/** The two rare filters, Races and Edited, behind one button that counts what is on. */
export function MoreMenu({ race, edited, onChange }: MoreMenuProps) {
  const count = Number(race) + Number(edited);
  return (
    <Popover>
      <MenuButton icon={<SlidersHorizontal className="size-4" />}>
        Filters
        {count > 0 && (
          <span
            className={cn(
              "bg-primary text-primary-foreground -mr-1 rounded-full px-1.5 text-xs tabular-nums",
            )}
          >
            {count}
          </span>
        )}
      </MenuButton>
      <PopoverContent className="flex w-auto min-w-56 flex-col gap-1 p-3">
        <label className="flex items-center justify-between gap-6 py-1 text-sm">
          Races only
          <Switch checked={race} onCheckedChange={(next) => onChange({ race: next })} />
        </label>
        <label className="flex items-center justify-between gap-6 py-1 text-sm">
          Edited only
          <Switch checked={edited} onCheckedChange={(next) => onChange({ edited: next })} />
        </label>
      </PopoverContent>
    </Popover>
  );
}
