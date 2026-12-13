import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { useBasics } from "@/api/queries/useBasics";
import { useConfig } from "@/api/queries/useSettings";
import { normalizeChoices } from "@/lib/format";
import { useUnitsStore } from "@/store/units";

/**
 * Puts the saved units in force once the server has said what they are. Renders nothing.
 * A demo saves nothing (it is read-only), so there the visitor's own choices, kept in this
 * browser, are left alone.
 */
export function UnitsSync() {
  const demo = useConfig().data?.demo;
  const basics = useBasics().data;
  const setChoices = useUnitsStore((state) => state.setChoices);
  const distance = useUnitsStore((state) => state.choices.distance);
  const client = useQueryClient();
  const previous = useRef(distance);
  // An activity's splits are a kilometre or a mile long depending on the distance unit, so
  // a change refetches them. Everything else is stored in base units and stays cached.
  useEffect(() => {
    if (previous.current === distance) return;
    previous.current = distance;
    void client.invalidateQueries({ queryKey: ["activity"] });
  }, [distance, client]);
  useEffect(() => {
    if (demo !== false || !basics) return;
    setChoices(normalizeChoices(basics.unit_choices, basics.units));
  }, [demo, basics, setChoices]);
  return null;
}
