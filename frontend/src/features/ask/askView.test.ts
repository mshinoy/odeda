import { describe, expect, it } from "vitest";
import { lookedAt, privacyLine, toolWords } from "@/features/ask/askView";

describe("what the assistant looked at", () => {
  it("names each tool once, in the order it was used", () => {
    const tools = [{ tool: "compare_periods" }, { tool: "weekly_summary" }, { tool: "compare_periods" }];
    expect(lookedAt(tools)).toBe("Looked at: two periods side by side, the weekly summary.");
  });

  it("says nothing when it looked at nothing", () => {
    expect(lookedAt([])).toBe("");
  });

  it("keeps a tool it has no words for", () => {
    expect(toolWords("something_new")).toBe("something_new");
  });
});

describe("the privacy line", () => {
  it("says the questions are sent out when the model is a hosted one", () => {
    const line = privacyLine({ leaves_machine: true, model: "gpt-x", provider: "openai" });
    expect(line).toContain("sent to openai");
    expect(line).toContain("numbers they touch");
  });

  it("says nothing leaves the network for a local model", () => {
    const line = privacyLine({ leaves_machine: false, model: "llama3", provider: "ollama" });
    expect(line).toContain("Nothing leaves it");
  });
});
