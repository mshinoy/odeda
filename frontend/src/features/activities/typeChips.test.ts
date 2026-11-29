import { describe, expect, it } from "vitest";
import { splitTypes } from "@/features/activities/typeChips";

const TYPES = ["running", "cycling", "walking", "strength_training", "swimming", "other"];

describe("splitTypes", () => {
  it("shows the most common few and puts the rest behind More", () => {
    expect(splitTypes(TYPES, null)).toEqual({
      shown: ["running", "cycling", "walking", "strength_training"],
      more: ["swimming", "other"],
    });
  });

  it("keeps a chosen rare type on show, so the filter in force is never hidden", () => {
    const { shown, more } = splitTypes(TYPES, "other");
    expect(shown).toEqual(["running", "cycling", "walking", "strength_training", "other"]);
    expect(more).toEqual(["swimming"]);
  });

  it("has nothing behind More when the list is short", () => {
    expect(splitTypes(["running", "cycling"], null)).toEqual({
      shown: ["running", "cycling"],
      more: [],
    });
  });

  it("shows a type from the URL before the list has loaded", () => {
    expect(splitTypes([], "running")).toEqual({ shown: ["running"], more: [] });
  });

  it("does not repeat a chosen type that was already shown", () => {
    expect(splitTypes(TYPES, "cycling").shown.filter((t) => t === "cycling")).toHaveLength(1);
  });
});
