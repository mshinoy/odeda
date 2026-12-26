// Which video lengths suit a year in a style. One that does not is greyed out with the reason,
// and never swapped for another behind the viewer's back.
import { dialOf } from "@/features/recap/dial";
import { recapDuration, type RecapLook } from "@/features/recap/drawRecap";
import { SLOT_CEILING_S, SLOT_FLOOR_S, type RecapLength } from "@/features/recap/pacing";
import { lineClock, type RecapModel } from "@/features/recap/recapModel";
import { timelineOf } from "@/features/recap/timeline";

type Style = RecapLook["style"];

/** Why a length cannot work for this year in this style, or null when it can. */
export function lengthProblem(
  model: RecapModel,
  style: Style,
  length: RecapLength,
): "too short" | "too long" | null {
  if (length === "auto") return null;
  const single = style === "timeline" || style === "dial";
  const slot =
    style === "timeline"
      ? timelineOf(model, length).slot
      : style === "dial"
        ? dialOf(model, length).slot
        : lineClock(length).room / Math.max(model.items.length, 1);
  // The line styles draw many routes at once, so no year is too busy for them.
  if (single && slot < SLOT_FLOOR_S - 1e-9) return "too short";
  // What the style takes by itself is never too long.
  if (slot > SLOT_CEILING_S - 1e-9 && length > recapDuration(model, { style })) return "too long";
  return null;
}

/** The length to play: the one asked for, or the style's own where that cannot work. */
export function usableLength(
  model: RecapModel,
  { style, length = "auto" }: Pick<RecapLook, "style" | "length">,
): RecapLength {
  return lengthProblem(model, style, length) ? "auto" : length;
}
