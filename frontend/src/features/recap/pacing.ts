// How a recap spends a length the viewer chose. Each style plans its year anew for the seconds
// it has, rather than playing faster or slower: words keep a readable time on screen, and the
// activities share the rest. "auto" is not planned here: each style keeps its own clock.
export type RecapLength = "auto" | 15 | 30 | 45 | 60;
export type ChosenSeconds = Exclude<RecapLength, "auto">;

/** The least an activity can have a screen to itself for: a frame or two, about what a very
 * busy year's own clock gives it. */
export const SLOT_FLOOR_S = 0.05;
/** One on screen for longer than this is a wait. */
export const SLOT_CEILING_S = 5.5;
const DRAW_EASY_S = 0.8;
const DRAW_CEILING_S = 4.4;

/** A time that grows with the video: `at15` seconds of a 15 s one, `at60` of a minute. */
export const grown = (length: number, at15: number, at60: number) =>
  at15 + ((at60 - at15) * (length - 15)) / 45;

/** How long a route takes to draw in its slot: all of a short one; a long one leaves a moment
 * to look at the finished line. */
export const drawFor = (slot: number) =>
  slot <= DRAW_EASY_S ? slot : Math.min(DRAW_CEILING_S, Math.max(DRAW_EASY_S, slot * 0.8));

/** What races or moves may take of `room`: a share of it, less when `n` activities need it. */
export const spare = (room: number, n: number, share: number) =>
  Math.max(0, Math.min(share * room, room - n * SLOT_FLOOR_S));

/** Something worked out once for each model and length. */
export function perLength<M extends object, T>(make: (model: M, length: RecapLength) => T) {
  const known = new WeakMap<M, Map<RecapLength, T>>();
  return (model: M, length: RecapLength = "auto"): T => {
    const lengths = known.get(model) ?? new Map<RecapLength, T>();
    known.set(model, lengths);
    const found = lengths.get(length);
    if (found !== undefined) return found;
    const made = make(model, length);
    lengths.set(length, made);
    return made;
  };
}
