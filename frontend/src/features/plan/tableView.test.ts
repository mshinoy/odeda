import { describe, expect, it } from "vitest";
import type { PlanTableSummary } from "@/api/queries/usePlan";
import {
  layoutBody,
  planDayLabel,
  previewLines,
  sportsPhrase,
  withDay,
} from "@/features/plan/tableView";

function summary(over: Partial<PlanTableSummary> = {}): PlanTableSummary {
  return {
    status: "preview",
    name: "Made-up plan",
    weeks: 12,
    week1_monday: "2026-10-26",
    effective_day: "2026-11-30",
    first_day: "2026-11-30",
    last_day: "2027-01-15",
    sessions: 34,
    skipped_before: 25,
    sports: ["cross", "running"],
    goal: { name: "Half Marathon", date: "2027-01-15", distance_m: 21097.5 },
    layout: [
      { plan_weekday: 1, plan_day: "Tue", role: "run", my_weekday: 0, my_day: "Mon", note: null },
      { plan_weekday: 6, plan_day: "Sun", role: "long", my_weekday: 4, my_day: "Fri", note: null },
    ],
    weekly: [],
    sample_week: { week: 6, sessions: [] },
    unreadable: [],
    warnings: [],
    refused: null,
    calendar_set_aside: 27,
    replaces: [],
    peak_run_km: 37.1,
    plan_id: null,
    ...over,
  };
}

describe("sportsPhrase", () => {
  it("reads as a list", () => {
    expect(sportsPhrase(["cross", "running"])).toBe("cross-training and running");
    expect(sportsPhrase(["running"])).toBe("running");
    expect(sportsPhrase(["cross", "running", "swimming"])).toBe(
      "cross-training, running and swimming",
    );
  });
});

describe("previewLines", () => {
  it("says when it takes over, what is left out and the goal", () => {
    const text = previewLines(summary()).map((l) => l.text);
    expect(text[0]).toContain("34 sessions");
    expect(text.some((t) => t.includes("25 earlier sessions left out"))).toBe(true);
    expect(text.some((t) => t.includes("keep the calendar's numbers"))).toBe(true);
    expect(text.some((t) => t.includes("Goal race: Half Marathon"))).toBe(true);
  });

  it("says what the calendar still judges and what stops counting", () => {
    const text = previewLines(summary()).find((l) => l.text.startsWith("Judged from"))?.text;
    expect(text).toContain("cross-training and running");
    expect(text).toContain("still judged from your calendar");
    expect(text).toContain("27 calendar sessions");
  });

  it("puts a refusal first, as a warning", () => {
    const [first] = previewLines(summary({ refused: "9 of 20 cells could not be read" }));
    expect(first).toEqual({ text: "9 of 20 cells could not be read", warning: true });
  });

  it("says it stops the plan followed now", () => {
    const text = previewLines(summary({ replaces: ["Old plan"] })).map((l) => l.text);
    expect(text.some((t) => t.includes("Stops the plan you follow now (Old plan)"))).toBe(true);
  });

  it("passes the importer's warnings through as warnings", () => {
    const lines = previewLines(summary({ warnings: ["2 tune-up races"] }));
    expect(lines.at(-1)).toEqual({ text: "2 tune-up races", warning: true });
  });

  it("does not mention earlier sessions when none were left out", () => {
    const text = previewLines(summary({ skipped_before: 0 }))
      .map((l) => l.text)
      .join(" ");
    expect(text).not.toContain("earlier session");
  });
});

describe("the layout", () => {
  const rows = summary().layout;
  const [, sunday] = rows;

  it("names a plan day with its role", () => {
    if (!sunday) throw new Error("the fixture has a Sunday row");
    expect(planDayLabel(sunday)).toBe("Sunday, long run");
  });

  it("is sent as the plan weekday to yours", () => {
    expect(layoutBody(rows)).toEqual({ "1": 0, "6": 4 });
  });

  it("changes one day and keeps the rest", () => {
    expect(withDay(rows, 6, 5)).toEqual({ "1": 0, "6": 5 });
  });
});
