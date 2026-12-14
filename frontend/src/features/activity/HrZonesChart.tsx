import { useMemo } from "react";
import type { HrZoneTime } from "@/api/adapters";
import { EChart } from "@/charts/EChart";
import { buildHrZonesOption, HR_ZONES_CHART_HEIGHT } from "@/charts/hrZones/buildHrZonesOption";
import { useTokens } from "@/design/theme";
import { setupSummary, type ZoneSetup } from "@/lib/hrZones";

export function HrZonesChart({
  zones,
  setup = null,
}: {
  zones: readonly HrZoneTime[];
  /** The zone setup the time was counted against, when known. */
  setup?: ZoneSetup | null;
}) {
  const tokens = useTokens();
  const option = useMemo(
    () => buildHrZonesOption({ zones, tokens, setup }),
    [zones, tokens, setup],
  );
  return (
    <div className="flex flex-col gap-2">
      <EChart option={option} height={HR_ZONES_CHART_HEIGHT} />
      {setup && (
        <p className="text-muted-foreground text-xs">
          Garmin&apos;s zones that day: {setupSummary(setup)}. Hover a zone for its heart rates.
          {setup.assumed &&
            " This run is older than Odeda's record, so these are the earliest it holds."}
        </p>
      )}
    </div>
  );
}
