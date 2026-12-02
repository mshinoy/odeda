// What the Ask page says around an answer, in words. Pure, so what the owner is told about
// privacy and about where a number came from is tested rather than hoped for.
import type { AssistantConfig } from "@/api/queries/useAssistant";

const TOOL_WORDS: Record<string, string> = {
  overview: "an overview of your data",
  weekly_summary: "the weekly summary",
  personal_bests: "your personal bests",
  efforts_over_time: "a distance's best effort by year",
  compare_periods: "two periods side by side",
  weather_effect: "the heat effect",
  load_status: "your training load",
  health_trend: "a body or recovery trend",
  find_activities: "an activity search",
  plan_status: "your plan",
};

export function toolWords(tool: string): string {
  return TOOL_WORDS[tool] ?? tool;
}

/** "Looked at: two periods side by side, the weekly summary." Each tool once, in order. */
export function lookedAt(tools: readonly { tool: string; error?: string | null }[]): string {
  const seen: string[] = [];
  for (const t of tools) {
    const w = toolWords(t.tool);
    if (!seen.includes(w)) seen.push(w);
  }
  return seen.length === 0 ? "" : `Looked at: ${seen.join(", ")}.`;
}

/** Where a question goes, said plainly, so nobody finds out afterwards. */
export function privacyLine(config: Pick<AssistantConfig, "leaves_machine" | "model" | "provider">): string {
  return config.leaves_machine
    ? `Your questions, and the numbers they touch, are sent to ${config.provider} (${config.model}). Nothing else in Odeda is.`
    : `Your questions go to ${config.model} on your own network. Nothing leaves it.`;
}

export const EXAMPLES = [
  "How has my 5K best changed by year?",
  "Compare this autumn with last autumn: why am I slower?",
  "What did my training load do over the last two months?",
  "How is my weight trending, and is it related to my pace?",
] as const;
