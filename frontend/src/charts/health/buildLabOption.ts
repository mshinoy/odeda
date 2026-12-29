// One lab test over time: the results as points on a line, the lab's range shaded behind
// them and the athlete's own target as a dashed line. Dates are spaced as they fell, since
// results come months apart and not evenly.
import type { LabResult, LabTest } from "@/api/queries/useLabs";
import {
  axisLabelStyle,
  chartGrid,
  gridLineStyle,
  quietAxis,
  tooltipHtml,
  tooltipStyle,
} from "@/charts/chrome";
import type { ChartOption } from "@/charts/echarts";
import type { ColorTokens } from "@/design/tokens";
import { fontFamily, fontSize } from "@/design/typography";
import { formatDate, formatMonth } from "@/lib/format";

export interface LabSeries {
  /** Numeric results in the latest result's unit, oldest first. */
  points: LabResult[];
  /** Results left off because they are words, or in another unit. */
  omitted: number;
  /** The newest range the lab printed, in that unit. */
  range: { low: number | null; high: number | null; text: string } | null;
}

export function labSeries(test: LabTest): LabSeries {
  const unit = test.latest.unit.trim().toLowerCase();
  const sameUnit = test.results.filter((r) => r.unit.trim().toLowerCase() === unit);
  const points = sameUnit.filter((r) => r.value != null);
  const ranged = [...sameUnit].reverse().find((r) => r.ref_low != null || r.ref_high != null);
  return {
    points,
    omitted: test.results.length - points.length,
    range: ranged
      ? { low: ranged.ref_low ?? null, high: ranged.ref_high ?? null, text: ranged.reference }
      : null,
  };
}

/** Y bounds that keep every result, both ends of the range and the target in view. */
export function labBounds(values: readonly number[]): { min: number; max: number } {
  const low = Math.min(...values);
  const high = Math.max(...values);
  const pad = (high - low || Math.abs(high) || 1) * 0.15;
  const min = low - pad;
  // A concentration is never below nothing, so the axis is not either.
  return { min: low >= 0 ? Math.max(min, 0) : min, max: high + pad };
}

/** Results closer than this are labelled by day: month names alone would repeat. */
const DAY_LABELS_UNDER_DAYS = 150;

function axisDate(points: readonly LabResult[]): (value: number) => string {
  const first = Date.parse(points[0]?.day ?? "");
  const last = Date.parse(points[points.length - 1]?.day ?? "");
  const byDay = (last - first) / 86_400_000 < DAY_LABELS_UNDER_DAYS;
  return (value) => {
    const iso = new Date(value).toISOString().slice(0, 10);
    return byDay ? formatDate(iso) : formatMonth(iso.slice(0, 7));
  };
}

const axisNumber = (value: number) => String(Number(value.toPrecision(3)));

export function buildLabOption(test: LabTest, tokens: ColorTokens): ChartOption {
  const { points, range } = labSeries(test);
  const target = test.target?.value ?? null;
  const bounds = labBounds(
    [...points.map((p) => p.value), range?.low, range?.high, target].filter(
      (v): v is number => typeof v === "number",
    ),
  );

  return {
    animation: false,
    textStyle: { fontFamily },
    grid: chartGrid({ left: 48, right: 64 }),
    xAxis: {
      type: "time",
      ...quietAxis,
      splitLine: { show: false },
      splitNumber: 4,
      // Never closer than a day, so two results a week apart are not labelled by the hour.
      minInterval: 86_400_000,
      axisLabel: {
        ...axisLabelStyle(tokens),
        hideOverlap: true,
        formatter: axisDate(points),
      },
    },
    yAxis: {
      type: "value",
      min: bounds.min,
      max: bounds.max,
      ...quietAxis,
      splitLine: gridLineStyle(tokens),
      // The padded ends are not round numbers, so they are left unlabelled.
      axisLabel: {
        ...axisLabelStyle(tokens),
        showMinLabel: false,
        showMaxLabel: false,
        formatter: axisNumber,
      },
    },
    tooltip: {
      trigger: "item",
      ...tooltipStyle(tokens),
      formatter: (params) => {
        const point = Array.isArray(params) ? undefined : points[params.dataIndex];
        if (!point) return "";
        return tooltipHtml(
          {
            heading: formatDate(point.day),
            rows: [
              { label: test.test, value: `${point.value_text} ${point.unit}`.trim() },
              ...(point.reference ? [{ label: "Lab range", value: point.reference }] : []),
            ],
          },
          tokens,
        );
      },
    },
    series: [
      {
        type: "line",
        name: test.test,
        data: points.map((p) => [p.day, p.value as number]),
        color: tokens.ink,
        lineStyle: { color: tokens.ink, width: 2 },
        symbol: "circle",
        symbolSize: 8,
        emphasis: { disabled: true },
        ...(range
          ? {
              markArea: {
                silent: true,
                itemStyle: { color: tokens.status.good, opacity: 0.14 },
                data: [[{ yAxis: range.low ?? bounds.min }, { yAxis: range.high ?? bounds.max }]],
              },
            }
          : {}),
        ...(target !== null
          ? {
              markLine: {
                silent: true,
                symbol: "none",
                animation: false,
                lineStyle: { color: tokens.accent, type: "dashed", width: 1.5 },
                label: {
                  formatter: "Target",
                  position: "end",
                  color: tokens.accent,
                  fontFamily,
                  fontSize: fontSize.caption,
                },
                data: [{ yAxis: target }],
              },
            }
          : {}),
      },
    ],
  };
}
