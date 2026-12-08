// Date ranges as chips: the common windows one click away, and a custom range that opens
// with real dates in it, never two empty pickers.

export type PresetId = "all" | "30d" | "90d" | "year" | "last-year" | "custom";

export interface Range {
  /** YYYY-MM-DD, inclusive; null for no bound. */
  start: string | null;
  end: string | null;
}

export const PRESETS: readonly { id: Exclude<PresetId, "custom">; label: string }[] = [
  { id: "all", label: "All time" },
  { id: "30d", label: "30 days" },
  { id: "90d", label: "90 days" },
  { id: "year", label: "This year" },
  { id: "last-year", label: "Last year" },
];

/** A local calendar day as YYYY-MM-DD. `Date#toISOString` would shift it by the offset. */
export function isoDay(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function daysBefore(today: Date, days: number): string {
  const d = new Date(today.getFullYear(), today.getMonth(), today.getDate() - days);
  return isoDay(d);
}

/** The range a preset stands for, counted back from `today`. */
export function presetRange(id: Exclude<PresetId, "custom">, today: Date): Range {
  const year = today.getFullYear();
  switch (id) {
    case "all":
      return { start: null, end: null };
    // "30 days" is today and the 29 before it, so the window holds 30 calendar days.
    case "30d":
      return { start: daysBefore(today, 29), end: isoDay(today) };
    case "90d":
      return { start: daysBefore(today, 89), end: isoDay(today) };
    case "year":
      return { start: `${year}-01-01`, end: isoDay(today) };
    case "last-year":
      return { start: `${year - 1}-01-01`, end: `${year - 1}-12-31` };
  }
}

/**
 * Which chip is lit: the preset whose range this is exactly, otherwise custom. A page whose
 * default is the whole of the stored data passes it as `allTime`, so its default view lights
 * "All time" and not "Custom".
 */
export function activePreset(range: Range, today: Date, allTime?: Range): PresetId {
  for (const { id } of PRESETS) {
    const r = id === "all" && allTime ? allTime : presetRange(id, today);
    if (r.start === range.start && r.end === range.end) return id;
  }
  return "custom";
}

/** Where a custom range starts from when chosen: the last 30 days, so the pickers open full. */
export function customStart(today: Date): Range {
  return presetRange("30d", today);
}

const SHORT_DAY = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "2-digit",
});

function shortDay(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return SHORT_DAY.format(new Date(y ?? 1970, (m ?? 1) - 1, d ?? 1));
}

/** What a range is called on a button or chip: its preset's name, else the dates themselves. */
export function rangeLabel(range: Range, today: Date): string {
  const id = activePreset(range, today);
  const preset = PRESETS.find((p) => p.id === id);
  if (preset) return preset.label;
  if (range.start && range.end) return `${shortDay(range.start)} – ${shortDay(range.end)}`;
  if (range.start) return `From ${shortDay(range.start)}`;
  if (range.end) return `Until ${shortDay(range.end)}`;
  return "All time";
}
