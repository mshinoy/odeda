// Which type chips are shown and which wait behind "More". The list comes most common
// first, so the first few cover nearly everything; a chosen type is always on show, so the
// filter in force is never hidden.

/** Chips shown before the rest go behind "More". */
export const SHOWN_TYPES = 4;

export function splitTypes(
  types: readonly string[],
  value: string | null,
  max: number = SHOWN_TYPES,
): { shown: string[]; more: string[] } {
  // A type from the URL stays visible even before the list of types has loaded.
  const all = value && !types.includes(value) ? [value, ...types] : [...types];
  const shown = all.slice(0, max);
  if (value && !shown.includes(value)) shown.push(value);
  return { shown, more: all.filter((t) => !shown.includes(t)) };
}
