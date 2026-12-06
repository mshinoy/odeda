import { describe, expect, it } from "vitest";
import type { GarminExportStatus } from "@/api/queries/useGarminExport";
import { finishedSentence, readingPercent, writtenSummary } from "@/features/settings/garminExportSummary";

const base: GarminExportStatus = { state: "done", filename: "e.zip", done: 2, total: 2 };

describe("writtenSummary", () => {
  it("lists what was read, singular when it is one", () => {
    expect(writtenSummary({ activities: 1204, sleep: 1, hrv: 0 })).toBe("1,204 activities, 1 night of sleep");
  });
  it("says so when nothing was recognised", () => {
    expect(writtenSummary({})).toBe("nothing it recognised");
  });
});

describe("readingPercent", () => {
  it("holds at 99 until the server says done", () => {
    expect(readingPercent({ state: "running", done: 10, total: 10 })).toBe(99);
    expect(readingPercent({ state: "done", done: 10, total: 10 })).toBe(100);
  });
  it("is zero before the total is known", () => {
    expect(readingPercent({ state: "running", done: 0, total: 0 })).toBe(0);
  });
});

describe("finishedSentence", () => {
  it("reports skipped files and that the export is a snapshot", () => {
    const text = finishedSentence({
      ...base,
      result: { zip: "e.zip", members_scanned: 2, written: { activities: 3 }, unrecognised_count: 0, undecodable_count: 2 },
    });
    expect(text).toContain("3 activities");
    expect(text).toContain("2 files could not be read");
    expect(text).toContain("snapshot");
  });
  it("shows an error as it is, and nothing while idle", () => {
    expect(finishedSentence({ ...base, state: "error", error: "boom" })).toBe("boom");
    expect(finishedSentence({ ...base, state: "idle" })).toBeNull();
  });
});
