// GPX and TCX, read with patterns rather than a DOM: only a handful of tags matter, and it
// runs the same in the browser and in a test.
import { summarise, type FileActivity, type TrackPoint } from "@/features/recap/files/track";

const tag = (xml: string, name: string) =>
  new RegExp(`<(?:\\w+:)?${name}(?:\\s[^>]*)?>([^<]*)<`).exec(xml)?.[1]?.trim();

const number = (text: string | undefined) => {
  const value = text === undefined || text === "" ? NaN : Number(text);
  return Number.isFinite(value) ? value : null;
};

const seconds = (text: string | undefined) => {
  const value = text ? Date.parse(text) : NaN;
  return Number.isFinite(value) ? value / 1000 : null;
};

export function parseGpx(xml: string): FileActivity | null {
  const points: TrackPoint[] = [];
  for (const match of xml.matchAll(/<trkpt\b([^>]*?)(?:\/>|>([\s\S]*?)<\/trkpt>)/g)) {
    const [, attributes = "", body = ""] = match;
    points.push({
      lat: number(/\blat=["']([^"']+)/.exec(attributes)?.[1]),
      lon: number(/\blon=["']([^"']+)/.exec(attributes)?.[1]),
      time: seconds(tag(body, "time")),
      altitudeM: number(tag(body, "ele")),
    });
  }
  return summarise(points, { type: tag(xml.slice(xml.indexOf("<trk>")), "type") });
}

export function parseTcx(xml: string): FileActivity | null {
  const points: TrackPoint[] = [];
  for (const [, body = ""] of xml.matchAll(/<Trackpoint>([\s\S]*?)<\/Trackpoint>/g)) {
    points.push({
      lat: number(tag(body, "LatitudeDegrees")),
      lon: number(tag(body, "LongitudeDegrees")),
      time: seconds(tag(body, "Time")),
      altitudeM: number(tag(body, "AltitudeMeters")),
    });
  }
  // A lap states its own distance and timer time, which hold up without GPS too.
  let distance = 0;
  let time = 0;
  for (const [, lap = ""] of xml.matchAll(/<Lap\b[^>]*>([\s\S]*?)<\/Lap>/g)) {
    const head = lap.split("<Track>")[0] ?? "";
    distance += number(tag(head, "DistanceMeters")) ?? 0;
    time += number(tag(head, "TotalTimeSeconds")) ?? 0;
  }
  return summarise(points, {
    type: /<Activity\s[^>]*Sport=["']([^"']+)/.exec(xml)?.[1],
    startS: seconds(tag(xml, "Id")) ?? undefined,
    distanceM: distance || undefined,
    movingS: time || undefined,
  });
}
