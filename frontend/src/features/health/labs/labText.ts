// How a lab result reads. Values are shown as the lab wrote them and never converted;
// the words say where a number sits against a range and nothing about what that means.
import type { LabResult, LabTest } from "@/api/queries/useLabs";
import { formatSigned, MISSING, writtenDecimals } from "@/lib/format";

export const STATUS_LABEL: Record<NonNullable<LabResult["status"]>, string> = {
  low: "Below range",
  in: "In range",
  high: "Above range",
};

export function valueText(result: LabResult): string {
  return result.unit === "" ? result.value_text : `${result.value_text} ${result.unit}`;
}

export function changeText(test: LabTest): string {
  if (test.change == null || !test.previous) return MISSING;
  const digits = Math.max(
    writtenDecimals(test.latest.value_text),
    writtenDecimals(test.previous.value_text),
  );
  return formatSigned(test.change, digits);
}

export function targetText(target: NonNullable<LabTest["target"]>): string {
  return `${target.kind === "max" ? "Under" : "Over"} ${String(target.value)}`;
}

/** ECG readings are listed apart from the blood tests: many rows, no charts yet. */
export function isEcg(test: LabTest): boolean {
  return test.test.toLowerCase().startsWith("ecg");
}

/** The date a report's file name starts with, the way results files are usually named. */
export function dayFromFilename(name: string): string | null {
  return /^\d{4}-\d{2}-\d{2}/.exec(name)?.[0] ?? null;
}
