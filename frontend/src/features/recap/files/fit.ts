// The part of the FIT format the recap needs: each record's position, time and altitude, and
// the session's own totals. Everything else is stepped over by the sizes the file declares.
import {
  summarise,
  type FileActivity,
  type Stated,
  type TrackPoint,
} from "@/features/recap/files/track";

/** FIT counts seconds from the last day of 1989. */
const FIT_EPOCH_S = 631_065_600;
const DEGREES = 180 / 2 ** 31;
const SESSION = 18;
const RECORD = 20;
const ACTIVITY = 34;
const SPORTS: Record<number, string> = { 1: "running", 2: "cycling", 11: "walking", 17: "hiking" };

interface Field {
  number: number;
  size: number;
  type: number;
}
interface Definition {
  message: number;
  little: boolean;
  fields: Field[];
  /** Developer fields are only skipped. */
  extra: number;
}

/** A field's value, or null for the "no value" the format writes for one. */
function value(data: DataView, at: number, field: Field, little: boolean): number | null {
  const type = field.type & 0x1f;
  if (field.size === 1) {
    const v = type === 1 ? data.getInt8(at) : data.getUint8(at);
    return v === (type === 1 ? 0x7f : 0xff) ? null : v;
  }
  if (field.size === 2) {
    const v = type === 3 ? data.getInt16(at, little) : data.getUint16(at, little);
    return v === (type === 3 ? 0x7fff : 0xffff) ? null : v;
  }
  if (field.size === 4) {
    const v = type === 5 ? data.getInt32(at, little) : data.getUint32(at, little);
    return v === (type === 5 ? 0x7fffffff : 0xffffffff) ? null : v;
  }
  return null;
}

export function parseFit(bytes: Uint8Array): FileActivity | null {
  const data = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  if (bytes.length < 12 || String.fromCharCode(...bytes.subarray(8, 12)) !== ".FIT") return null;
  let p = data.getUint8(0);
  const end = Math.min(bytes.length, p + data.getUint32(4, true));
  const definitions: Definition[] = [];
  const points: TrackPoint[] = [];
  const stated: Stated = {};
  let lastTime = 0;
  let activityUtc: number | null = null;
  let activityLocal: number | null = null;

  while (p < end) {
    const header = data.getUint8(p++);
    const compressed = (header & 0x80) !== 0;
    if (!compressed && header & 0x40) {
      const little = data.getUint8(p + 1) === 0;
      const count = data.getUint8(p + 4);
      const definition: Definition = {
        message: data.getUint16(p + 2, little),
        little,
        fields: [],
        extra: 0,
      };
      p += 5;
      for (let i = 0; i < count; i++, p += 3)
        definition.fields.push({
          number: data.getUint8(p),
          size: data.getUint8(p + 1),
          type: data.getUint8(p + 2),
        });
      if (header & 0x20) {
        const developers = data.getUint8(p++);
        for (let i = 0; i < developers; i++, p += 3) definition.extra += data.getUint8(p + 1);
      }
      definitions[header & 0x0f] = definition;
      continue;
    }
    const definition = definitions[compressed ? (header >> 5) & 0x03 : header & 0x0f];
    if (!definition) break;
    const size = definition.fields.reduce((sum, f) => sum + f.size, definition.extra);
    if (p + size > end) break;
    const values = new Map<number, number | null>();
    let at = p;
    for (const field of definition.fields) {
      values.set(field.number, value(data, at, field, definition.little));
      at += field.size;
    }
    p += size;
    const get = (n: number) => values.get(n) ?? null;
    let time = get(253);
    // A compressed header carries the low five bits of the time since the last full one.
    if (compressed) time = lastTime + (((header & 0x1f) - (lastTime & 0x1f) + 32) & 0x1f);
    if (time !== null) lastTime = time;

    if (definition.message === RECORD) {
      const [lat, lon] = [get(0), get(1)];
      const altitude = get(78) ?? get(2);
      points.push({
        lat: lat === null ? null : lat * DEGREES,
        lon: lon === null ? null : lon * DEGREES,
        time: time === null ? null : time + FIT_EPOCH_S,
        altitudeM: altitude === null ? null : altitude / 5 - 500,
      });
    } else if (definition.message === SESSION) {
      // A multisport file has several sessions: the distances and times add up.
      const [start, sport, distance, ascent] = [get(2), get(5), get(9), get(22)];
      // Moving time where the watch writes it; otherwise the time its timer ran.
      const timer = get(59) ?? get(8);
      if (start !== null) stated.startS ??= start + FIT_EPOCH_S;
      if (sport !== null) stated.type ??= SPORTS[sport] ?? "other";
      if (distance !== null) stated.distanceM = (stated.distanceM ?? 0) + distance / 100;
      if (timer !== null) stated.movingS = (stated.movingS ?? 0) + timer / 1000;
      if (ascent !== null) stated.elevationGainM = (stated.elevationGainM ?? 0) + ascent;
    } else if (definition.message === ACTIVITY) {
      activityUtc = time;
      activityLocal = get(5);
    }
  }
  // Without a session this is a settings or monitoring file, not an activity.
  if (stated.type === undefined) return null;
  if (activityUtc !== null && activityLocal !== null) stated.offsetS = activityLocal - activityUtc;
  return summarise(points, stated);
}
