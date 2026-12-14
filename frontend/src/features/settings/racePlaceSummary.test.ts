import { describe, expect, it } from "vitest";
import type { RacePlace } from "@/api/queries/useRacePlace";
import { parseCoordinates, sourceLine } from "@/features/settings/racePlaceSummary";

const place = (over: Partial<RacePlace> = {}): RacePlace => ({
  saved: { name: null, timezone: null, lat: null, lon: null },
  name: { value: null, source: null },
  timezone: { value: "Asia/Qatar", source: "owner" },
  lat: { value: null, source: null },
  lon: { value: null, source: null },
  complete: false,
  race: "Doha Half",
  ...over,
});

describe("parseCoordinates", () => {
  it("reads a point, or neither", () => {
    expect(parseCoordinates("25.32", "51.53")).toEqual({ lat: 25.32, lon: 51.53 });
    expect(parseCoordinates(" ", "")).toEqual({ lat: null, lon: null });
  });
  it("refuses half a point and a point off the globe", () => {
    expect(parseCoordinates("25.3", "")).toHaveProperty("error");
    expect(parseCoordinates("95", "10")).toHaveProperty("error");
    expect(parseCoordinates("10", "181")).toHaveProperty("error");
    expect(parseCoordinates("abc", "10")).toHaveProperty("error");
  });
});

describe("sourceLine", () => {
  it("says the weather cannot be asked for without a point", () => {
    expect(sourceLine(place())).toContain("cannot be asked for");
    expect(sourceLine(place())).toContain("your own time zone");
  });
  it("names what the calendar event gives", () => {
    const line = sourceLine(
      place({
        timezone: { value: "Europe/London", source: "calendar" },
        lat: { value: 51.5, source: "calendar" },
        lon: { value: -0.12, source: "calendar" },
        complete: true,
      }),
    );
    expect(line).toBe(
      "Doha Half’s calendar event gives the time zone and latitude, which wins over what is saved here.",
    );
  });
  it("is empty when Settings gives everything", () => {
    const all = place({
      timezone: { value: "Asia/Kolkata", source: "settings" },
      lat: { value: 19, source: "settings" },
      lon: { value: 72, source: "settings" },
      complete: true,
    });
    expect(sourceLine(all)).toBe("");
  });
});
