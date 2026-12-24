import { describe, expect, it } from "vitest";
import { footerBase, footerLayout, RECAP_SIZES, STORY_CLEAR } from "@/features/recap/drawRecap";

describe("the footer's place", () => {
  it("stays above a story's reply bar", () => {
    expect(footerBase("story")).toBeLessThanOrEqual(RECAP_SIZES.story.height * (1 - STORY_CLEAR));
  });

  it("sits near the foot of a feed video", () => {
    expect(RECAP_SIZES.feed.height - footerBase("feed")).toBeLessThan(60);
  });

  it("never lets the name and the address collide, whatever the font measures", () => {
    const room = 952;
    for (let brandW = 200; brandW <= room; brandW += 50)
      for (let siteW = 200; siteW <= room; siteW += 50) {
        const at = footerLayout(brandW, siteW, room, 1600);
        if (at.stacked) expect(at.brandBase).toBeLessThan(1600 - 48);
        else expect(at.brandX + brandW).toBeLessThan(at.siteX);
        expect(at.ruleY).toBeLessThan(at.brandBase - 48);
      }
  });
});
