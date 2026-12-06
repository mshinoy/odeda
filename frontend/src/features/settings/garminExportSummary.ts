// The sentences the "Import your Garmin export" card shows, kept apart so they can be tested.
import type { GarminExportStatus } from "@/api/queries/useGarminExport";
import { formatInteger } from "@/lib/format";

const KINDS: Record<string, [string, string]> = {
  activities: ["activity", "activities"],
  sleep: ["night of sleep", "nights of sleep"],
  hrv: ["day of HRV", "days of HRV"],
  wellness: ["day of daily stats", "days of daily stats"],
  body: ["weigh-in", "weigh-ins"],
};

/** "1,204 activities, 980 nights of sleep": what was read, in the order people care about. */
export function writtenSummary(written: Record<string, number>): string {
  const parts = Object.keys(KINDS)
    .map((key) => ({ key, n: written[key] ?? 0 }))
    .filter(({ n }) => n > 0)
    .map(({ key, n }) => `${formatInteger(n)} ${KINDS[key]?.[n === 1 ? 0 : 1] ?? key}`);
  return parts.length > 0 ? parts.join(", ") : "nothing it recognised";
}

/** Reading progress as a whole percent, never past 99 until the server says it is done. */
export function readingPercent(status: Pick<GarminExportStatus, "state" | "done" | "total">): number {
  if (status.state === "done") return 100;
  if (status.total <= 0) return 0;
  return Math.min(99, Math.floor((status.done / status.total) * 100));
}

export function finishedSentence(status: GarminExportStatus): string | null {
  if (status.state === "error") return status.error ?? "The import failed.";
  if (status.state !== "done" || !status.result) return null;
  const skipped = status.result.undecodable_count;
  const note = skipped > 0 ? ` ${formatInteger(skipped)} files could not be read and were skipped.` : "";
  return `Read ${writtenSummary(status.result.written)} from ${status.filename ?? "the export"}.${note} The export is a snapshot: to stay current, connect Garmin or import a fresh export every few months.`;
}
