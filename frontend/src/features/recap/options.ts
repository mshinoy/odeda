import type { RecapLook, RecapSize, RecapStyle } from "@/features/recap/drawRecap";

export const STYLES: [RecapStyle, string][] = [
  ["months", "Months"],
  ["glyph", "Glyph"],
  ["stack", "Stack"],
  ["warp", "Warp"],
  ["timeline", "Timeline"],
  ["dial", "Dial"],
];
export const SIZES: [RecapSize, string][] = [
  ["story", "Story 9:16"],
  ["feed", "Feed 3:4"],
];
export const THEMES: [RecapLook["theme"], string][] = [
  ["dark", "Dark"],
  ["light", "Light"],
];
