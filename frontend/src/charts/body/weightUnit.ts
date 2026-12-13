import type { BodySeries } from "@/api/queries/useBody";
import { weightValue } from "@/lib/format";

const convert = (values: readonly (number | null)[]): (number | null)[] =>
  values.map((value) => (value === null ? null : weightValue(value)));

/**
 * The body series with every mass in the weight unit on screen. The API sends kilograms;
 * a chart scales and labels what it is given, so it is converted once at the top and the
 * axis, ticks and tooltip then all agree.
 */
export function inWeightUnit(series: BodySeries): BodySeries {
  return {
    ...series,
    weight_kg: convert(series.weight_kg),
    trend_kg: convert(series.trend_kg),
    fat_kg: convert(series.fat_kg),
    lean_kg: convert(series.lean_kg),
  };
}
