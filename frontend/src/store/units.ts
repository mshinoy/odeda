import { create } from "zustand";
import { setUnitSystem, type UnitSystem } from "@/lib/format";

const STORAGE_KEY = "odeda.units";

export function isUnitSystem(value: unknown): value is UnitSystem {
  return value === "metric" || value === "imperial";
}

/** This browser's last known choice, so the first paint is already in the right unit. */
function remembered(): UnitSystem {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (isUnitSystem(stored)) return stored;
  } catch {
    // Storage blocked or unavailable: metric, the default.
  }
  return "metric";
}

function remember(units: UnitSystem): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, units);
  } catch {
    // Not remembered; the server (or the next visit's default) still decides.
  }
}

interface UnitsState {
  units: UnitSystem;
  setUnits: (units: UnitSystem) => void;
}

const initial = remembered();
setUnitSystem(initial);

/**
 * Metric or imperial. The formatters read it from `lib/format.ts`; this store exists so the
 * app can re-render everything when it changes. On a real install the server's saved value
 * wins (see `UnitsSync`); on the read-only demo this browser's choice is the only record.
 */
export const useUnitsStore = create<UnitsState>()((set, get) => ({
  units: initial,
  setUnits: (units) => {
    if (units === get().units) return;
    // The formatters first, so the render the store triggers already uses the new unit.
    setUnitSystem(units);
    remember(units);
    set({ units });
  },
}));
