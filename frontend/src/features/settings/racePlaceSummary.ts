import type { RacePlace } from "@/api/queries/useRacePlace";

/** The form's coordinates, or the reason they cannot be sent. Both or neither. */
export function parseCoordinates(
  lat: string,
  lon: string,
): { lat: number | null; lon: number | null } | { error: string } {
  const blank = (s: string) => s.trim() === "";
  if (blank(lat) && blank(lon)) return { lat: null, lon: null };
  if (blank(lat) || blank(lon)) return { error: "Give both a latitude and a longitude, or neither." };
  const la = Number(lat);
  const lo = Number(lon);
  if (!Number.isFinite(la) || la < -90 || la > 90) {
    return { error: "Latitude is a number from -90 to 90." };
  }
  if (!Number.isFinite(lo) || lo < -180 || lo > 180) {
    return { error: "Longitude is a number from -180 to 180." };
  }
  return { lat: la, lon: lo };
}

/** Where each part is read from, in a sentence: "The race's calendar event gives the time zone." */
export function sourceLine(place: RacePlace): string {
  const calendar = (["name", "timezone", "lat", "lon"] as const).filter(
    (k) => place[k].source === "calendar",
  );
  const label: Record<string, string> = {
    name: "place",
    timezone: "time zone",
    lat: "latitude",
    lon: "longitude",
  };
  const parts: string[] = [];
  if (calendar.length > 0) {
    const names = calendar.filter((k) => k !== "lon").map((k) => label[k]);
    parts.push(
      `${place.race ?? "The race"}’s calendar event gives the ${names.join(" and ")}, which wins over what is saved here.`,
    );
  }
  if (place.timezone.source === "owner") {
    parts.push("No race time zone is set, so calendars and imports use your own time zone.");
  }
  if (!place.complete) {
    parts.push("With no latitude and longitude the race-morning weather cannot be asked for.");
  }
  return parts.join(" ");
}
