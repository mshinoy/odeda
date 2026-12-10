import { useEffect } from "react";
import { useBasics } from "@/api/queries/useBasics";
import { useConfig } from "@/api/queries/useSettings";
import { useUnitsStore } from "@/store/units";

/**
 * Puts the saved unit system in force once the server has said what it is. Renders nothing.
 * A demo saves nothing (it is read-only), so there the visitor's own choice, kept in this
 * browser, is left alone.
 */
export function UnitsSync() {
  const demo = useConfig().data?.demo;
  const saved = useBasics().data?.units;
  const setUnits = useUnitsStore((state) => state.setUnits);
  useEffect(() => {
    if (demo === false && saved) setUnits(saved);
  }, [demo, saved, setUnits]);
  return null;
}
