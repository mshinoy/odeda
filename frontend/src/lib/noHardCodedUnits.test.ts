import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

// The unit lives in lib/format.ts. A number formatted and then followed by a typed "km",
// "/km", "km/h" or "°C" shows kilometres to someone who chose miles, and it is the easiest
// mistake to make again (a new card, a new tooltip). This reads the source and fails on it.

const SRC = join(__dirname, "..");

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sources(path);
    const isCode = /\.(ts|tsx)$/.test(name) && !/\.test\./.test(name) && name !== "schema.ts";
    return isCode && !path.endsWith(join("lib", "format.ts")) ? [path] : [];
  });
}

const FORBIDDEN: { name: string; pattern: RegExp }[] = [
  {
    name: "a formatted number followed by a typed unit",
    pattern: /\$\{\s*format\w+\([^`]*\)\s*\}\s*(?:km\b|\/km|°C|m\b(?!in))/,
  },
  { name: "a typed /km pace unit", pattern: /\}\s*\/km|\/km`|["']\s?\/km["']/ },
  { name: "a typed km/h", pattern: /km\/h["'`]/ },
  { name: "a typed kg beside a formatted number", pattern: /\}\s*kg\b|["'`]kg["'`]/ },
  {
    name: "a unit read from the whole preset instead of the measure's own choice",
    pattern: /getUnitSystem\(\)\s*[=!]==/,
  },
  {
    name: "JSX text with a typed unit after a formatted number",
    pattern: /\{format\w+\([^}]*\)\}\s*km\b/,
  },
];

describe("no hard-coded units next to formatted numbers", () => {
  const files = sources(SRC);

  it("finds the source to check", () => {
    expect(files.length).toBeGreaterThan(100);
  });

  for (const { name, pattern } of FORBIDDEN) {
    it(`has none of: ${name}`, () => {
      const hits = files.flatMap((file) =>
        readFileSync(file, "utf8")
          .split("\n")
          .map((line, i) => ({ file: file.replace(SRC, "src"), line: i + 1, text: line.trim() }))
          .filter(
            ({ text }) =>
              !text.startsWith("//") &&
              !text.startsWith("*") &&
              !text.startsWith("/*") &&
              pattern.test(text),
          ),
      );
      expect(hits).toEqual([]);
    });
  }
});
