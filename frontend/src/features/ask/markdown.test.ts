import { describe, expect, it } from "vitest";
import { parseBlocks, parseInline } from "@/features/ask/markdown";

describe("parseInline", () => {
  it("marks bold, italic and code, and leaves the rest plain", () => {
    expect(parseInline("a **b** *c* `d` e")).toEqual([
      { text: "a " }, { text: "b", bold: true }, { text: " " },
      { text: "c", italic: true }, { text: " " }, { text: "d", code: true }, { text: " e" },
    ]);
  });
  it("keeps markup-looking text as text", () => {
    expect(parseInline("<b>x</b> 2 * 3")).toEqual([{ text: "<b>x</b> 2 * 3" }]);
  });
});

describe("parseBlocks", () => {
  it("reads headings, bullets and paragraphs", () => {
    const b = parseBlocks("**Short answer:** yes.\n\n**Body (body_trend)**\n- one\n- **two** kg\n\nEnd");
    expect(b.map((x) => x.kind)).toEqual(["p", "h", "ul", "p"]);
    const ul = b[2];
    expect(ul?.kind === "ul" && ul.items).toHaveLength(2);
  });
  it("groups numbered lists and joins wrapped lines", () => {
    const b = parseBlocks("1. a\n2. b\nline one\nline two");
    expect(b.map((x) => x.kind)).toEqual(["ol", "p"]);
  });
  it("is empty for empty text", () => {
    expect(parseBlocks("  \n ")).toEqual([]);
  });
});
