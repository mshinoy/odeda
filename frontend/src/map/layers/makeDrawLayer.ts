// The path being drawn across a recording gap: a solid line from the last recorded point,
// through every click, to the first recorded point after, with a dot on each click so it
// can be counted and undone. Solid and in the activity's own colour, against the dashed
// grey of an estimate, because this one is a decision and not a guess.
import { PathLayer, ScatterplotLayer } from "@deck.gl/layers";
import { hexToRgba } from "@/design/scales";
import type { ColorTokens } from "@/design/tokens";

export const DRAW_PATH_LAYER_ID = "gap-draw-path";
export const DRAW_POINTS_LAYER_ID = "gap-draw-points";

export interface Drawing {
  /** `[lon, lat]` of the last recorded point before the gap. */
  from: [number, number];
  /** `[lon, lat]` of the first recorded point after it. */
  to: [number, number];
  /** The clicks so far, `[lon, lat]`, in the order ridden. */
  points: [number, number][];
}

/** The whole line as it would be saved: the two recorded ends around the clicks. */
export function drawnPath(drawing: Drawing): [number, number][] {
  return [drawing.from, ...drawing.points, drawing.to];
}

export function makeDrawLayers(drawing: Drawing, tokens: ColorTokens) {
  const color = hexToRgba(tokens.kind.ride);
  return [
    new PathLayer<[number, number][]>({
      id: DRAW_PATH_LAYER_ID,
      data: [drawnPath(drawing)],
      getPath: (path) => path,
      getColor: color,
      getWidth: 4,
      widthUnits: "pixels",
      capRounded: true,
      jointRounded: true,
      pickable: false,
    }),
    new ScatterplotLayer<[number, number]>({
      id: DRAW_POINTS_LAYER_ID,
      data: drawing.points,
      getPosition: (p) => p,
      getFillColor: color,
      getLineColor: hexToRgba(tokens.surface),
      getRadius: 5,
      radiusUnits: "pixels",
      stroked: true,
      lineWidthUnits: "pixels",
      getLineWidth: 2,
      pickable: false,
    }),
  ];
}
