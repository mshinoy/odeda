import { describe, expect, it } from "vitest";
import { footerBase, RECAP_SIZES, STORY_CLEAR } from "@/features/recap/drawRecap";

describe("the footer's place", () => {
  it("stays above a story's reply bar", () => {
    expect(footerBase("story")).toBeLessThanOrEqual(RECAP_SIZES.story.height * (1 - STORY_CLEAR));
  });

  it("sits near the foot of a feed video", () => {
    expect(RECAP_SIZES.feed.height - footerBase("feed")).toBeLessThan(60);
  });
});
