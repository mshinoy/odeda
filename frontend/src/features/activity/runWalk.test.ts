import { describe, expect, it } from "vitest";
import type { RunWalkSummary } from "@/api/adapters";
import { driftLine, duration, headline, steadiness, steps, strip, totals } from "@/features/activity/runWalk";

const RW: RunWalkSummary = {
  pattern: "4:00 run / 1:00 walk",
  runs: 8,
  walks: 8,
  medianRunS: 240,
  medianWalkS: 60,
  runPaceSPerKm: 435,
  walkPaceSPerKm: 625,
  runSharePct: 80,
  runsNearTypicalPct: 100,
  walksNearTypicalPct: 100,
  drift: { runSeconds: [240, 240], runPaceSPerKm: [435, 437], runHr: [125, 126] },
  stretches: [
    { kind: "run", seconds: 240, paceSPerKm: 435, hr: 125 },
    { kind: "walk", seconds: 60, paceSPerKm: 625, hr: 110 },
  ],
};

describe("runWalk", () => {
  it("states what was done", () => {
    expect(headline(RW)).toBe("8 runs of about 4:00 with 8 walks of about 1:00. 80 % of the time was running.");
  });

  it("states how even it was as facts, with no verdict", () => {
    expect(steadiness(RW)).toBe("100 % of the runs and 100 % of the walks were within a fifth of the usual length.");
    expect(steadiness({ ...RW, runsNearTypicalPct: 40 })).not.toMatch(/uneven|even:/i);
  });

  it("only mentions drift that is real", () => {
    expect(driftLine(RW)).toBeNull();
    const drifted = { ...RW, drift: { runSeconds: [240, 180], runPaceSPerKm: [435, 470], runHr: [125, 133] } };
    expect(driftLine(drifted)).toBe(
      "First third against last: run stretches went from 4:00 to 3:00, run pace from 7:15 to 7:50 /km, heart rate while running from 125 to 133.",
    );
  });

  it("draws each stretch as wide as it lasted", () => {
    const s = strip(RW);
    expect(s.map((x) => x.kind)).toEqual(["run", "walk"]);
    expect(s[0]?.widthPct).toBeCloseTo(80);
    expect(s[1]?.title).toBe("Walk 1: 1:00 at 10:25 /km, 110 bpm");
  });
});

describe("steps, totals and duration", () => {
  const rw = {
    stretches: [
      { kind: "run", seconds: 240, paceSPerKm: 480, hr: 140 },
      { kind: "walk", seconds: 60, paceSPerKm: null, hr: null },
      { kind: "run", seconds: 230, paceSPerKm: 490, hr: 145 },
    ],
  } as unknown as Parameters<typeof steps>[0];
  it("puts each stretch on a time axis", () => {
    expect(steps(rw).map((s) => [s.kind, s.startS, s.seconds])).toEqual([
      ["run", 0, 240], ["walk", 240, 60], ["run", 300, 230],
    ]);
  });
  it("adds up run and walk time", () => {
    expect(totals(rw)).toEqual({ runS: 470, walkS: 60, totalS: 530 });
  });
  it("writes a duration", () => {
    expect(duration(2051)).toBe("34:11");
    expect(duration(3725)).toBe("1:02:05");
    expect(duration(59)).toBe("0:59");
  });
});
