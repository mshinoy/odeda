// One recovery metric a day, with its own 28-day rolling baseline over it. The two are
// told apart by weight, not colour: the daily reading is a hairline, the baseline — the
// thing worth reading — is the solid line, labelled at its end.
import type { MetricTrend } from "@/api/queries/useHealth";
import { decimalStep, padded, quantileRange, snapToStep, withMinSpan } from "@/charts/axisScale";
import {
  axisLabelStyle,
  gridLineStyle,
  hoveredIndex,
  quietAxis,
  tooltipHtml,
  tooltipStyle,
  type TooltipCard,
} from "@/charts/chrome";
import type { ChartOption } from "@/charts/echarts";
import { dayAxis, HEALTH_CHART_GRID } from "@/charts/health/dayAxis";
import { dayHeading, type Resolution } from "@/charts/health/resolution";
import type { ColorTokens } from "@/design/tokens";
import { fontFamily, fontSize } from "@/design/typography";
import { scaled, type HealthMetric } from "@/features/health/healthMetrics";
import { formatDecimal, formatSigned, formatWithUnit, MISSING } from "@/lib/format";

/** A day a newer watch took over, to mark on the chart: the two instruments differ. */
export interface WatchSwitchMark {
  day: string;
  /** What to call the watch, e.g. "Fenix 8"; null for one with no name. */
  label: string | null;
}

/**
 * Where on the day axis each switch lands: the first plotted day on or after it (a week
 * point is the week's first day), none when it falls outside the plotted span.
 */
export function switchMarkers(
  days: readonly string[],
  switches: readonly WatchSwitchMark[],
): { axisDay: string; label: string }[] {
  if (days.length === 0) return [];
  const last = days[days.length - 1] ?? "";
  return switches.flatMap((sw) => {
    if (sw.day < (days[0] ?? "") || sw.day > last) return [];
    const axisDay = days.find((d) => d >= sw.day);
    return axisDay ? [{ axisDay, label: sw.label ?? "New watch" }] : [];
  });
}

export interface MetricTrendInput {
  /** Already at `resolution`: a week's mean per point when that is "week". */
  trend: MetricTrend;
  metric: HealthMetric;
  tokens: ColorTokens;
  today?: Date;
  resolution?: Resolution;
  /** Days a newer watch took over, marked as a vertical line. */
  switches?: readonly WatchSwitchMark[];
}

export const BASELINE_LABEL = "28-day";

const MAX_Y_INTERVALS = 3;
// Fraction of the data's span added above and below the line.
const Y_PADDING = 0.05;

export interface MetricScale {
  min: number;
  max: number;
  step: number;
}

/** Y bounds and a tick step on round values, or null when nothing was recorded. */
export function metricTrendScale(
  values: readonly (number | null)[],
  metric: HealthMetric,
): MetricScale | null {
  const range = quantileRange(values, 0, 1);
  if (range === null) return null;

  const spread = padded(withMinSpan(range, metric.minSpan), Y_PADDING);
  const step = decimalStep(spread[1] - spread[0], MAX_Y_INTERVALS);
  const [snappedMin, max] = snapToStep(spread, step);
  const min = metric.floor === undefined ? snappedMin : Math.max(snappedMin, metric.floor);
  return { min, max, step };
}

/**
 * "Sep 23" over the reading, the 28-day baseline and the gap between them; "Week of
 * Sep 23" and the week's mean when a point is a week.
 */
export function metricTrendTooltip(
  trend: MetricTrend,
  metric: HealthMetric,
  index: number,
  today?: Date,
  resolution: Resolution = "day",
  tokens?: ColorTokens,
): TooltipCard | null {
  const day = trend.days[index];
  if (day === undefined) return null;
  const value = scaled(trend.values[index] ?? null, metric);
  const baseline = scaled(trend.roll28[index] ?? null, metric);
  const gap = value !== null && baseline !== null ? value - baseline : null;
  const withUnit = (number: number | null) =>
    number === null ? MISSING : formatWithUnit(number, metric.unit, metric.digits);
  return {
    heading: dayHeading(day, resolution, today),
    rows: [
      { label: metric.label, value: withUnit(value), color: tokens?.inkMuted },
      { label: BASELINE_LABEL, value: withUnit(baseline), color: tokens?.ink },
      {
        label: "vs 28-day",
        value:
          gap === null
            ? MISSING
            : `${formatSigned(gap, metric.digits)}${metric.unit ? ` ${metric.unit}` : ""}`,
      },
    ],
  };
}

export function buildMetricTrendOption({
  trend,
  metric,
  tokens,
  today,
  resolution = "day",
  switches = [],
}: MetricTrendInput): ChartOption {
  const marks = switchMarkers(trend.days, switches);
  const values = trend.values.map((value) => scaled(value, metric));
  const baseline = trend.roll28.map((value) => scaled(value, metric));
  const scale = metricTrendScale(values, metric);

  return {
    animation: false,
    textStyle: { fontFamily },
    grid: HEALTH_CHART_GRID,
    xAxis: dayAxis(trend.days, tokens, today),
    yAxis: {
      type: "value",
      min: scale?.min,
      max: scale?.max,
      interval: scale?.step,
      ...quietAxis,
      splitLine: gridLineStyle(tokens),
      // The unit once, on the top tick, as the pace axis carries "/km".
      axisLabel: {
        ...axisLabelStyle(tokens),
        formatter: (value: number) =>
          scale !== null && value === scale.max
            ? formatWithUnit(value, metric.unit, metric.digits)
            : formatDecimal(value, metric.digits),
      },
    },
    tooltip: {
      trigger: "axis",
      ...tooltipStyle(tokens),
      axisPointer: { type: "line", lineStyle: { color: tokens.cursor, width: 1 } },
      formatter: (params) => {
        const index = hoveredIndex(params);
        const card =
          index === null
            ? null
            : metricTrendTooltip(trend, metric, index, today, resolution, tokens);
        return card ? tooltipHtml(card, tokens) : "";
      },
    },
    series: [
      {
        type: "line",
        name: metric.label,
        data: values,
        color: tokens.inkMuted,
        lineStyle: { color: tokens.inkMuted, width: 1 },
        emphasis: { disabled: true },
        showSymbol: false,
        // A gap in the data is a night the watch was off, not a straight line through it.
        connectNulls: false,
      },
      {
        type: "line",
        name: BASELINE_LABEL,
        data: baseline,
        color: tokens.ink,
        lineStyle: { color: tokens.ink, width: 2 },
        emphasis: { disabled: true },
        showSymbol: false,
        // A trailing 28-day mean is null only when all 28 of those days are, so the
        // one thing joining across it would draw is a baseline for a month the watch
        // was off. It breaks where the daily line does.
        connectNulls: false,
        endLabel: {
          show: true,
          formatter: BASELINE_LABEL,
          color: tokens.ink,
          fontFamily,
          fontSize: fontSize.caption,
        },
        // Where the watch changed: the readings on either side are two instruments.
        ...(marks.length > 0
          ? {
              markLine: {
                silent: true,
                symbol: "none",
                animation: false,
                lineStyle: { color: tokens.inkMuted, type: "dashed", width: 1 },
                label: {
                  show: true,
                  formatter: "{b}",
                  position: "insideEndTop",
                  color: tokens.inkMuted,
                  fontFamily,
                  fontSize: fontSize.caption,
                },
                data: marks.map((m) => ({ name: m.label, xAxis: m.axisDay })),
              },
            }
          : {}),
      },
    ],
  };
}
