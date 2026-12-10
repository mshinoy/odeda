import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryClient";
import { useConfig } from "@/api/queries/useSettings";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { isUnitSystem, useUnitsStore } from "@/store/units";

/**
 * Metric or imperial. Only the display changes: everything is stored in metres and
 * seconds, so choosing again never loses anything. On a read-only demo the choice is kept
 * in this browser alone.
 */
export function UnitsPicker() {
  const demo = useConfig().data?.demo ?? false;
  const units = useUnitsStore((state) => state.units);
  const setUnits = useUnitsStore((state) => state.setUnits);
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: async (next: "metric" | "imperial") =>
      unwrap(await api.PUT("/api/units", { body: { units: next } })),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.basics }),
  });

  return (
    <div className="flex max-w-md flex-col gap-1.5">
      <span id="units-label" className="text-sm leading-none font-medium">
        Units
      </span>
      <ToggleGroup
        type="single"
        size="sm"
        value={units}
        aria-labelledby="units-label"
        className="justify-start"
        onValueChange={(next) => {
          // Radix sends "" when the active item is pressed again; keep the choice.
          if (!isUnitSystem(next)) return;
          setUnits(next);
          if (!demo) save.mutate(next);
        }}
      >
        <ToggleGroupItem value="metric" className="px-3 text-xs">
          Metric
        </ToggleGroupItem>
        <ToggleGroupItem value="imperial" className="px-3 text-xs">
          Imperial
        </ToggleGroupItem>
      </ToggleGroup>
      <p className="text-muted-foreground text-xs">
        Kilometres, min/km, metres and °C, or miles, min/mile, feet and °F. Only the display
        changes; nothing stored is touched.
      </p>
      {save.error && <p className="text-delta-bad text-sm">{save.error.message}</p>}
    </div>
  );
}
