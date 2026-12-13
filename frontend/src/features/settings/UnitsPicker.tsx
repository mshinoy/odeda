import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryClient";
import { useConfig } from "@/api/queries/useSettings";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { MEASURES, type Measure, UNIT_TABLE, presetOf } from "@/lib/format";
import { isUnitSystem, useUnitsStore } from "@/store/units";

/** What each measure is for, in the words the settings page uses. */
const MEASURE_LABELS: Record<Measure, { title: string; hint: string }> = {
  distance: { title: "Distance", hint: "runs, rides, routes, weekly totals" },
  pace: { title: "Pace", hint: "running and walking pace" },
  speed: { title: "Speed", hint: "rides and other speeds" },
  wind: { title: "Wind", hint: "the weather on an activity or a race morning" },
  temperature: { title: "Temperature", hint: "weather and heat" },
  elevation: { title: "Climb and height", hint: "climb, elevation, stride length" },
  rain: { title: "Rain", hint: "rain or snow depth" },
  weight: { title: "Weight", hint: "body weight and what you lift" },
};

/**
 * Metric or Imperial in one click, then any measure on its own (miles with °C, say, or wind
 * in knots). Only the display changes: everything is stored in metres, seconds, Celsius and
 * kilograms, so choosing again never loses anything. On a read-only demo the choices are
 * kept in this browser alone.
 */
export function UnitsPicker() {
  const demo = useConfig().data?.demo ?? false;
  const choices = useUnitsStore((state) => state.choices);
  const setPreset = useUnitsStore((state) => state.setPreset);
  const setMeasure = useUnitsStore((state) => state.setMeasure);
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: async (body: {
      units?: "metric" | "imperial";
      measures?: Record<string, string>;
    }) => unwrap(await api.PUT("/api/units", { body })),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.basics }),
  });
  const preset = presetOf(choices);

  return (
    <div className="flex max-w-xl flex-col gap-3">
      <div className="flex flex-col gap-1.5">
        <span id="units-label" className="text-sm leading-none font-medium">
          Units
        </span>
        <ToggleGroup
          type="single"
          size="sm"
          value={preset ?? ""}
          aria-labelledby="units-label"
          className="justify-start"
          onValueChange={(next) => {
            // Radix sends "" when the active item is pressed again; keep the choice.
            if (!isUnitSystem(next)) return;
            setPreset(next);
            if (!demo) save.mutate({ units: next });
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
          {preset
            ? "One click sets every measure below. Change any of them on its own."
            : "Custom: a mix of the two. Metric or Imperial resets every measure."}{" "}
          Only the display changes; nothing stored is touched.
        </p>
      </div>
      <dl className="flex flex-col gap-2.5">
        {MEASURES.map((measure) => (
          <div key={measure} className="flex flex-col gap-1">
            <dt id={`units-${measure}`} className="text-sm leading-none">
              {MEASURE_LABELS[measure].title}
              <span className="text-muted-foreground ml-2 text-xs">
                {MEASURE_LABELS[measure].hint}
              </span>
            </dt>
            <dd>
              <ToggleGroup
                type="single"
                size="sm"
                value={choices[measure]}
                aria-labelledby={`units-${measure}`}
                className="justify-start"
                onValueChange={(next) => {
                  if (!next || !(next in UNIT_TABLE[measure].units)) return;
                  setMeasure(measure, next);
                  if (!demo) save.mutate({ measures: { [measure]: next } });
                }}
              >
                {Object.entries(UNIT_TABLE[measure].units).map(([key, unit]) => (
                  <ToggleGroupItem key={key} value={key} className="px-3 text-xs">
                    {unit.name}
                  </ToggleGroupItem>
                ))}
              </ToggleGroup>
            </dd>
          </div>
        ))}
      </dl>
      {save.error && <p className="text-delta-bad text-sm">{save.error.message}</p>}
    </div>
  );
}
