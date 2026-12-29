import { useMemo } from "react";
import type { LabTest } from "@/api/queries/useLabs";
import { EChart } from "@/charts/EChart";
import { buildLabOption, labSeries } from "@/charts/health/buildLabOption";
import { useTokens } from "@/design/theme";

/** One test's trend, with a line under it saying what the shading and the dashes are. */
export function LabTrendChart({ test }: { test: LabTest }) {
  const tokens = useTokens();
  const option = useMemo(() => buildLabOption(test, tokens), [test, tokens]);
  const { omitted, range } = labSeries(test);
  const notes = [
    range ? `Shaded: the lab's range (${range.text}).` : "The lab printed no range.",
    test.target ? "Dashed: your target." : "",
    omitted > 0 ? `${String(omitted)} not drawn (words or another unit).` : "",
  ];

  return (
    <figure className="flex flex-col gap-1">
      <EChart option={option} height={220} />
      <figcaption className="text-muted-foreground text-xs">
        {notes.filter(Boolean).join(" ")}
      </figcaption>
    </figure>
  );
}
