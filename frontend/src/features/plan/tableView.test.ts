import { describe, expect, it } from "vitest";
import type { PlanTableSummary } from "@/api/queries/usePlan";
import {
  emptyGrid,
  gridToText,
  layoutBody,
  planDayLabel,
  previewLines,
  sportsPhrase,
  textToGrid,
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
    alongside: [],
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

describe("the plan as an editable grid", () => {
  const text = "Week\tMon\tTue\tWed\tThu\tFri\tSat\tSun\n1\tRest\t4.8 km run\tRest\tRest\tRest\tRest\t8 km run\n2\tRest\tRest\tRest\tRest\tRest\tRest\tHalf Marathon\nMenu\tlinks";

  it("reads a pasted table into weeks of seven cells and stops after the last week", () => {
    const g = textToGrid(text);
    expect(g).toHaveLength(2);
    expect(g?.[0]).toEqual(["Rest", "4.8 km run", "Rest", "Rest", "Rest", "Rest", "8 km run"]);
  });

  it("writes it back as a table the preview reads", () => {
    const g = (textToGrid(text) ?? []).map((r) => [...r]);
    g[0] = (g[0] ?? []).map((c, i) => (i === 2 ? "" : c));
    expect(gridToText(g).split("\n")[1]).toBe("1\tRest\t4.8 km run\tRest\tRest\tRest\tRest\t8 km run");
    expect(textToGrid(gridToText(g))).toEqual(g.map((r) => r.map((c) => c || "Rest")));
  });

  it("has no grid for a file with a row per session", () => {
    expect(textToGrid("week,day,session\n1,Tue,Run 5 km")).toBeNull();
    expect(textToGrid("date,title\n2026-12-01,Run")).toBeNull();
  });

  it("starts a blank plan from an empty paste", () => {
    expect(textToGrid("")).toEqual(emptyGrid(6));
  });

  it("says how far a swim plan goes", () => {
    const p = summary({ weekly: [{ week: 1, start: "2026-12-07", run_km: 0, cross_min: 0, swim_m: 2400, sessions: 1 }] });
    expect(previewLines(p).some((l) => l.text.includes("2400 m"))).toBe(true);
  });
});

describe("a plan beside another", () => {
  it("says what it runs beside", () => {
    const text = previewLines(summary({ alongside: ["Higdon"] })).map((l) => l.text);
    expect(text.some((t) => t.includes("beside Higdon"))).toBe(true);
  });
});
