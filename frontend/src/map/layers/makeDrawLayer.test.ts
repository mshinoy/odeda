import { describe, expect, it } from "vitest";
import { drawnPath } from "@/map/layers/makeDrawLayer";

describe("drawnPath", () => {
  it("brackets the clicks with the two recorded ends, in order", () => {
    const path = drawnPath({
      from: [51.49, 25.31],
      to: [51.55, 25.28],
      points: [
        [51.5, 25.3],
        [51.53, 25.29],
      ],
    });
    expect(path).toEqual([
      [51.49, 25.31],
      [51.5, 25.3],
      [51.53, 25.29],
      [51.55, 25.28],
    ]);
  });

  it("is the straight line between the ends before any click", () => {
    expect(drawnPath({ from: [1, 2], to: [3, 4], points: [] })).toEqual([
      [1, 2],
      [3, 4],
    ]);
  });
});
