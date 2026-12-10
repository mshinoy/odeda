import { describe, expect, it } from "vitest";
import type { Catchup } from "@/api/queries/usePlan";
import {
  catchupHeadline,
  longRunLine,
  progressLine,
  rulesLine,
  sessionLine,
  shortfallLine,
  SUGGESTION_NOTE,
  thisWeekLine,
  warningText,
} from "@/features/plan/catchupView";

const SHORT: NonNullable<Catchup["shortfall"]> = {
  reaches_plan: false,
  limited_weeks: 5,
  reachable_peak_km: 25.8,
  reachable_peak_week: "2027-01-04",
  plan_peak_km: 35.2,
  plan_peak_week: "2027-01-04",
  plan_overall_peak_km: 37.1,
  long_run_reaches_plan: false,
  long_run_peak_km: 14.1,
  long_run_peak_plan_km: 17.7,
};

function catchup(over: Partial<Catchup> = {}): Catchup {
  return {
    today: "2026-12-10",
    status: "ok",
    label: "A suggestion from your own numbers, not coaching or medical advice.",
    race: { name: "Doha Half", date: "2027-01-15", days_to_go: 36, weeks_to_go: 5.1 },
    base: {
      avg_weekly_km: 16,
      last7_km: 12,
      prior7_km: 14,
      longest_run_km: 7,
      longest_run_day: "2026-12-04",
    },
    ramp: { weekly_pct: 10, long_pct: 15 },
    weeks: [],
    shortfall: SHORT,
    progress: {
      standing: "behind",
      km_done_pct: 46,
      adherence_4wk: 38,
      base_km: 16,
      this_week_km: 4.2,
      this_week_path_km: 17.6,
      path_peak_pct_of_plan_peak: 69.5,
    },
    warnings: [],
    ...over,
  };
}

describe("catchupView", () => {
  it("says where the path starts and that it is recalculated", () => {
    const text = catchupHeadline(catchup());
    expect(text).toContain("16.0 km a week you really run");
    expect(text).toContain("36 days away");
    expect(text).toContain("recalculated");
  });

  it("explains why there is no path, in plain words", () => {
    expect(catchupHeadline(catchup({ status: "no_race" }))).toMatch(/No race/);
    expect(catchupHeadline(catchup({ status: "no_plan" }))).toMatch(/nothing to adjust/);
    expect(
      catchupHeadline(
        catchup({
          status: "no_base",
          base: { ...catchup().base, avg_weekly_km: 2.5 },
        }),
      ),
    ).toMatch(/2\.5 km a week.*too little/);
  });

  it("says plainly when the ramp cannot reach the plan, with the figure it can", () => {
    const line = shortfallLine(catchup());
    expect(line).toContain("cannot reach the plan's weekly totals");
    expect(line).toContain("25.8 km");
    expect(line).toContain("37.1 km");
  });

  it("says so when the ramp does reach the plan, and has nothing to say with no weeks", () => {
    const reaches = catchup({
      shortfall: { ...SHORT, reaches_plan: true, long_run_reaches_plan: true },
    });
    expect(shortfallLine(reaches)).toContain("reaches every week");
    expect(longRunLine(reaches)).toContain("reaches the plan's own");
    expect(shortfallLine(catchup({ shortfall: null }))).toBeNull();
  });

  it("names the long run as the session not to skip when it falls short", () => {
    expect(longRunLine(catchup())).toMatch(/14\.1 km, against the plan's 17\.7 km/);
  });

  it("keeps the behind verdict and the adherence figure beside the path", () => {
    const line = progressLine(catchup()) ?? "";
    expect(line).toContain("Behind the plan");
    expect(line).toContain("46%");
    expect(line).toContain("38%");
    expect(line).toContain("does not change that");
    expect(thisWeekLine(catchup())).toBe("This week: 4.2 km run of 17.6 km.");
  });

  it("words a jump warning as a warning, not a block", () => {
    const text = warningText({ code: "recent_jump", last7_km: 24, prior7_km: 20, pct: 20 });
    expect(text).toContain("20%");
    expect(text).toContain("the path still stands");
  });

  it("shows a session's distance against the plan's only when they differ", () => {
    const base = { day: "2026-12-11", title: "Long", kind: "long", role: "key", plan_km: 11.3 };
    expect(sessionLine({ ...base, suggested_km: 8 })).toMatch(/Long run · 8\.0 km \(plan 11\.3\)/);
    expect(sessionLine({ ...base, suggested_km: 11.3 })).not.toContain("plan");
  });

  it("says when a run is not needed this week", () => {
    const text = sessionLine({
      day: "2026-12-14",
      title: "Easy",
      kind: "easy",
      role: "regular",
      plan_km: 7.3,
      suggested_km: 0,
    });
    expect(text).toMatch(/none needed \(plan 7\.3 km\)/);
  });

  it("says the path is a floor when the last week is already above it", () => {
    const text = warningText({ code: "above_path", last7_km: 27.8, path_km: 17.3 });
    expect(text).toContain("a floor");
    expect(text).toContain("27.8 km");
  });

  it("carries the suggestion label and the rule", () => {
    expect(SUGGESTION_NOTE).toMatch(/not coaching or medical advice/);
    expect(rulesLine(catchup())).toContain("10% a week");
    expect(rulesLine(catchup())).toContain("adds none");
  });
});
