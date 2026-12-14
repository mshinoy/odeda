import { useCallback, useMemo } from "react";
import { withPaceWindow, withSmoothedColumns, type Activity } from "@/api/adapters";
import { buildStreamChartOption } from "@/charts/streamChart/buildStreamChartOption";
import { StreamChart } from "@/charts/streamChart/StreamChart";
import { streamXAxis } from "@/charts/streamChart/streamXAxis";
import { useTokens } from "@/design/theme";
import { MetricToggle } from "@/features/activity/MetricToggle";
import { formatBand, zoneBands } from "@/lib/hrZones";
import { hrZoneColor } from "@/design/scales";
import { availableMetrics, metricLabel, type MetricKey, metrics } from "@/lib/metrics";
import { useUiStore } from "@/store/ui";

/**
 * Pace is averaged over three minutes here. A run and walk session turns over every couple of
 * minutes, and anything shorter draws that rhythm instead of the run. Power and form get a
 * short window: enough to read, short enough to show each effort and recovery.
 */
const PACE_WINDOW_S = 180;
const BODY_WINDOW_S = 10;
const CHART_HEIGHT = 200;
const SHORT = new Set<MetricKey>(["power", "gct", "oscillation", "stride"]);

interface AlongTheRunProps {
  activity: Activity;
  colorBy: MetricKey;
  onColorBy: (key: MetricKey) => void;
}

/**
 * The whole activity as one line, whichever metric is chosen. The choice is the map's too,
 * so the route and the chart always tell the same story and there is one control, not two.
 * The crosshair is shared with the map as before.
 */
export function AlongTheRun({ activity, colorBy, onColorBy }: AlongTheRunProps) {
  const { streams, summary, zoneSetup } = activity;
  const tokens = useTokens();
  const setHover = useUiStore((state) => state.setHover);
  const clearHover = useUiStore((state) => state.clearHover);
  const hoverIndex = useUiStore((state) =>
    state.hover?.activityId === summary.id ? state.hover.index : null,
  );

  const options = availableMetrics(streams);
  const metric = options.find((m) => m.key === colorBy) ?? options[0] ?? metrics.pace;
  const xValues = useMemo(() => streamXAxis(streams).values, [streams]);
  const calmedPace = useMemo(() => withPaceWindow(streams, PACE_WINDOW_S), [streams]);
  const calmedBody = useMemo(() => withSmoothedColumns(streams, BODY_WINDOW_S), [streams]);
  const option = useMemo(
    () =>
      buildStreamChartOption({
        streams: metric.key === "pace" ? calmedPace : SHORT.has(metric.key) ? calmedBody : streams,
        metric,
        kind: summary.kind,
        tokens,
        ...(zoneSetup ? { zoneFloors: zoneSetup.floors } : {}),
      }),
    [calmedPace, calmedBody, streams, metric, summary.kind, tokens, zoneSetup],
  );

  const onHoverIndex = useCallback(
    (index: number | null) => {
      if (index === null) clearHover();
      else setHover({ activityId: summary.id, index });
    },
    [summary.id, setHover, clearHover],
  );

  if (options.length === 0) return null;
  return (
    <section
      aria-label="Along the activity"
      className="bg-card shadow-card flex flex-col gap-2 rounded-2xl border p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold">
          Along the {summary.kind === "ride" ? "ride" : "run"}
        </h2>
        <MetricToggle
          options={options}
          value={metric.key}
          kind={summary.kind}
          onChange={onColorBy}
          plain
        />
      </div>
      {/* Its own line, so a longer note on one tab never moves the buttons. */}
      <p className="text-muted-foreground min-h-4 text-xs">
        {metric.key === "pace"
          ? "Smoothed over three minutes. "
          : SHORT.has(metric.key)
            ? "Smoothed over 10 seconds. "
            : ""}
        The control colours the map too.
      </p>
      <StreamChart
        label={metricLabel(metric, summary.kind)}
        option={option}
        xValues={xValues}
        height={CHART_HEIGHT}
        hoverIndex={hoverIndex}
        onHoverIndex={onHoverIndex}
      />
      {metric.key === "hr" && zoneSetup && (
        <ul
          aria-label="Heart-rate zones"
          className="text-muted-foreground flex flex-wrap gap-x-4 gap-y-1 text-xs"
        >
          {zoneBands(zoneSetup).map((band) => (
            <li key={band.zone} className="flex items-center gap-1.5">
              <span
                aria-hidden
                className="inline-block h-2 w-2 rounded-full"
                style={{ backgroundColor: hrZoneColor(tokens, band.zone) }}
              />
              Z{band.zone} <span className="tabular-nums">{formatBand(band)}</span>
            </li>
          ))}
          {zoneSetup.assumed && (
            <li>Zones as Garmin has them now; this run is older than Odeda&apos;s record.</li>
          )}
        </ul>
      )}
    </section>
  );
}
