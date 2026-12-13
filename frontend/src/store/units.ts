import { create } from "zustand";
import {
  type Measure,
  type UnitChoices,
  type UnitSystem,
  normalizeChoices,
  presetChoices,
  presetOf,
  setUnitChoices,
} from "@/lib/format";

const PRESET_KEY = "odeda.units";
const CHOICES_KEY = "odeda.unitChoices";

export function isUnitSystem(value: unknown): value is UnitSystem {
  return value === "metric" || value === "imperial";
}

/**
 * This browser's last known choices, so the first paint is already in the right units. The
 * per-measure record wins; a browser that only has the older single "units" value (before
 * each measure had its own) gets that preset, so an imperial install stays imperial.
 */
function remembered(): UnitChoices {
  try {
    const raw = window.localStorage.getItem(CHOICES_KEY);
    if (raw) return normalizeChoices(JSON.parse(raw) as Record<string, unknown>);
    const preset = window.localStorage.getItem(PRESET_KEY);
    if (isUnitSystem(preset)) return presetChoices(preset);
  } catch {
    // Storage blocked, unavailable or unreadable: metric, the default.
  }
  return presetChoices("metric");
}

function remember(choices: UnitChoices): void {
  try {
    window.localStorage.setItem(CHOICES_KEY, JSON.stringify(choices));
    window.localStorage.setItem(PRESET_KEY, presetOf(choices) ?? "metric");
  } catch {
    // Not remembered; the server (or the next visit's default) still decides.
  }
}

/** One string that changes whenever any choice does, for a React key. */
export function choicesSignature(choices: UnitChoices): string {
  return JSON.stringify(choices);
}

interface UnitsState {
  choices: UnitChoices;
  /** Replaces every choice at once (the server's saved value, or a preset). */
  setChoices: (choices: UnitChoices) => void;
  setPreset: (preset: UnitSystem) => void;
  setMeasure: (measure: Measure, unit: string) => void;
}

const initial = remembered();
setUnitChoices(initial);

/**
 * The unit chosen for each measure. The formatters read it from `lib/format.ts`; this store
 * exists so the app can re-render everything when it changes. On a real install the server's
 * saved value wins (see `UnitsSync`); on the read-only demo this browser's choice is the only
 * record.
 */
export const useUnitsStore = create<UnitsState>()((set, get) => ({
  choices: initial,
  setChoices: (choices) => {
    if (choicesSignature(choices) === choicesSignature(get().choices)) return;
    // The formatters first, so the render the store triggers already uses the new units.
    setUnitChoices(choices);
    remember(choices);
    set({ choices });
  },
  setPreset: (preset) => get().setChoices(presetChoices(preset)),
  setMeasure: (measure, unit) => get().setChoices({ ...get().choices, [measure]: unit }),
}));
