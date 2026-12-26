import { describe, expect, it } from "vitest";
import type { RecapActivity } from "@/api/adapters";
import { dialOf } from "@/features/recap/dial";
import { recapDuration, warpCamera, type RecapStyle } from "@/features/recap/drawRecap";
import { encodePolyline } from "@/features/recap/files/track";
import { lengthProblem, usableLength } from "@/features/recap/lengths";
import { LENGTHS, STYLES } from "@/features/recap/options";
import { buildRecap, FPS, pacedLines, totalsAt } from "@/features/recap/recapModel";
import { cameraAt, beatAt, timelineOf, timelineTotals } from "@/features/recap/timeline";

const loop = (lat: number, lon: number) =>
  encodePolyline([
    [lat, lon],
    [lat + 0.005, lon],
    [lat + 0.005, lon + 0.005],
    [lat, lon + 0.005],
    [lat, lon],
  ]);

/** A year of `n` activities round Doha, every `raceEvery`th a race, every `awayEvery`th in London. */
const yearOf = (n: number, { raceEvery = 0, awayEvery = 0 } = {}) =>
  buildRecap(
    2026,
    Array.from({ length: n }, (_, i): RecapActivity => {
      const day = new Date(Date.UTC(2026, 0, 1 + Math.floor((i * 364) / n)));
      const away = awayEvery > 0 && i % awayEvery === awayEvery - 1;
      return {
        day: day.toISOString().slice(0, 10),
        type: "running",
        distanceM: 5000 + i,
        movingS: 1800,
        elevationGainM: 20,
        shape: away ? loop(51.5, -0.12) : loop(25.29 + (i % 7) / 500, 51.52 + (i % 5) / 500),
        race: raceEvery > 0 && i % raceEvery === raceEvery - 1,
      };
    }),
  );

const YEARS = {
  one: yearOf(1),
  quiet: yearOf(6, { raceEvery: 3 }),
  usual: yearOf(90, { raceEvery: 30, awayEvery: 20 }),
  busy: yearOf(400, { raceEvery: 20, awayEvery: 9 }),
};
const styles = STYLES.map(([style]) => style);
const chosen = LENGTHS.filter((l) => l !== "auto");
const each = styles.flatMap((style) => chosen.map((length) => [style, length] as const));

describe("a chosen length", () => {
  it.each(each)("makes %s exactly %i s, whatever the year", (style, length) => {
    for (const model of Object.values(YEARS)) {
      expect(recapDuration(model, { style, length })).toBe(length);
      expect(Number.isInteger(recapDuration(model, { style, length }) * FPS)).toBe(true);
    }
  });

  it("leaves auto as it was: 15 s for lines, what the year needs for the others", () => {
    for (const style of styles)
      expect(recapDuration(YEARS.usual, { style, length: "auto" })).toBe(
        recapDuration(YEARS.usual, { style }),
      );
    expect(recapDuration(YEARS.usual, { style: "months" })).toBe(15);
    expect(pacedLines(YEARS.usual, "auto")).toBe(YEARS.usual);
    expect(pacedLines(YEARS.usual, 15)).toBe(YEARS.usual);
    expect(timelineOf(YEARS.usual, "auto")).toBe(timelineOf(YEARS.usual));
    expect(timelineOf(YEARS.usual, 30)).not.toBe(timelineOf(YEARS.usual));
  });

  it("counts everything before the close, and ends the beats where the close begins", () => {
    for (const model of Object.values(YEARS))
      for (const length of chosen) {
        const lines = pacedLines(model, length);
        expect(totalsAt(lines, lines.highlightsFromS).count).toBe(model.items.length);
        expect(totalsAt(lines, lines.highlightsFromS).distanceM).toBeCloseTo(
          totalsAt(lines, Infinity).distanceM,
        );
        for (const plan of [timelineOf(model, length), dialOf(model, length)]) {
          expect(plan.beats.at(-1)?.to).toBeCloseTo(plan.finaleFrom);
          expect(plan.duration - plan.finaleFrom).toBeGreaterThan(2.7);
        }
        expect(timelineTotals(timelineOf(model, length), length).count).toBe(model.items.length);
      }
  });

  it("pulls the warp back by the end", () => {
    for (const length of chosen)
      expect(warpCamera(pacedLines(YEARS.usual, length), length)).toBeCloseTo(84);
  });
});

describe("pacing", () => {
  it("brings the warp to each route as its drawing ends", () => {
    const lines = pacedLines(YEARS.quiet, 30);
    lines.drawn.forEach((item, i) =>
      expect(warpCamera(lines, item.startS + item.drawS)).toBeCloseTo(i),
    );
  });

  it("shows a race long enough to read, and only as many as fit", () => {
    for (const length of chosen) {
      const races = timelineOf(YEARS.busy, length).beats.filter((b) => b.race > 0);
      for (const race of races) expect(race.to - race.from).toBeGreaterThanOrEqual(1);
    }
    // All three of a usual year, even in 15 s; the longest of a busy one, by their own number.
    expect(timelineOf(YEARS.usual, 15).beats.filter((b) => b.race > 0)).toHaveLength(3);
    const few = timelineOf(YEARS.busy, 30);
    expect(few.races).toBe(20);
    expect(few.beats.filter((b) => b.race > 0).at(-1)?.race).toBe(20);
  });

  it("turns the globe slowly enough to follow, and cuts the rest", () => {
    for (const length of chosen) {
      const dial = dialOf(YEARS.busy, length);
      for (const beat of dial.beats)
        if (beat.kind === "move") expect(beat.to - beat.from).toBeGreaterThanOrEqual(0.7);
      expect(dial.beats.filter((b) => b.kind === "item")).toHaveLength(400);
    }
  });

  it("keeps something moving in a quiet year", () => {
    const lines = pacedLines(YEARS.quiet, 30);
    lines.items.slice(1).forEach((item, i) => {
      const before = lines.items[i];
      expect(item.startS - (before ? before.startS + before.drawS : 0)).toBeLessThan(1.2);
    });
    for (const beat of timelineOf(YEARS.quiet, 30).beats)
      expect(beat.to - beat.from - beat.draw).toBeLessThan(3);
  });

  it("keeps the route being drawn in the timeline's view at every length", () => {
    for (const model of [YEARS.usual, YEARS.busy])
      for (const length of chosen) {
        const timeline = timelineOf(model, length);
        for (let f = 0; f < timeline.finaleFrom * FPS; f++) {
          const route = timeline.placed[beatAt(timeline, f / FPS)];
          const camera = cameraAt(timeline, f / FPS);
          if (!route) continue;
          const off = Math.max(Math.abs(route.x - camera.x), Math.abs(route.y - camera.y));
          expect(off).toBeLessThan(camera.half);
        }
      }
  });

  it("shows the same places on the dial at any length, so its maps are not fetched again", () => {
    const auto = dialOf(YEARS.usual);
    for (const length of chosen) {
      const dial = dialOf(YEARS.usual, length);
      expect(dial.places).toBe(auto.places);
      expect(dial.views).toBe(auto.views);
    }
  });
});

describe("lengths that cannot work", () => {
  const problems = (model: typeof YEARS.usual, style: RecapStyle) =>
    LENGTHS.map((length) => lengthProblem(model, style, length));

  it("offers them all for a usual year", () => {
    for (const style of styles)
      expect(problems(YEARS.usual, style)).toEqual([null, null, null, null, null]);
  });

  it("is too short only where each activity has the screen, and only for a busy year", () => {
    for (const style of ["timeline", "dial"] as const)
      expect(problems(YEARS.busy, style)).toEqual([null, "too short", null, null, null]);
    expect(problems(YEARS.busy, "months")).toEqual([null, null, null, null, null]);
  });

  it("is too long for a year with next to nothing in it", () => {
    for (const style of styles) {
      expect(problems(YEARS.one, style)).toEqual([null, null, "too long", "too long", "too long"]);
      expect(problems(YEARS.quiet, style)).toEqual([null, null, null, "too long", "too long"]);
    }
  });

  it("falls back to auto and nothing else", () => {
    expect(usableLength(YEARS.busy, { style: "timeline", length: 15 })).toBe("auto");
    expect(usableLength(YEARS.busy, { style: "timeline", length: 30 })).toBe(30);
    expect(usableLength(YEARS.busy, { style: "timeline" })).toBe("auto");
  });
});
