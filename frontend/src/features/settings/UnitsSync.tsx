import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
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
  const units = useUnitsStore((state) => state.units);
  const client = useQueryClient();
  const previous = useRef(units);
  // An activity's splits are a kilometre or a mile long depending on the unit, so a
  // change refetches them. Everything else is metres and seconds and stays cached.
  useEffect(() => {
    if (previous.current === units) return;
    previous.current = units;
    void client.invalidateQueries({ queryKey: ["activity"] });
  }, [units, client]);
  useEffect(() => {
    if (demo === false && saved) setUnits(saved);
  }, [demo, saved, setUnits]);
  return null;
}
