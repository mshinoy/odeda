import { deflateRawSync, gzipSync } from "node:zlib";
import { describe, expect, it } from "vitest";
import { parseFit } from "@/features/recap/files/fit";
import { readFiles, stravaTypes } from "@/features/recap/files/readFiles";
import { encodePolyline, simplify } from "@/features/recap/files/track";
import { parseGpx, parseTcx } from "@/features/recap/files/xml";
import { fromStrava } from "@/features/recap/strava";
import { decodePolyline } from "@/lib/polyline";

// Invented points, about 111 m apart going north.
const GPX = `<?xml version="1.0"?><gpx><trk><type>running</type><trkseg>
<trkpt lat="10.000" lon="20.000"><ele>5</ele><time>2026-03-04T06:00:00Z</time></trkpt>
<trkpt lat="10.001" lon="20.000"><ele>12</ele><time>2026-03-04T06:00:40Z</time></trkpt>
<trkpt lat="10.002" lon="20.000"><ele>11</ele><time>2026-03-04T06:01:20Z</time></trkpt>
</trkseg></trk></gpx>`;

const TCX = `  <?xml version="1.0"?><TrainingCenterDatabase><Activities><Activity Sport="Biking">
<Id>2026-04-05T07:00:00Z</Id><Lap><TotalTimeSeconds>600</TotalTimeSeconds>
<DistanceMeters>3000</DistanceMeters><Track>
<Trackpoint><Time>2026-04-05T07:00:00Z</Time><Position><LatitudeDegrees>10</LatitudeDegrees>
<LongitudeDegrees>20</LongitudeDegrees></Position><DistanceMeters>0</DistanceMeters></Trackpoint>
<Trackpoint><Time>2026-04-05T07:10:00Z</Time><Position><LatitudeDegrees>10.02</LatitudeDegrees>
<LongitudeDegrees>20</LongitudeDegrees></Position></Trackpoint>
</Track></Lap></Activity></Activities></TrainingCenterDatabase>`;

/** A FIT file with two records and a session, built from the format's own layout. */
function fit(sport: number): Uint8Array<ArrayBuffer> {
  const body: number[] = [];
  const u8 = (v: number) => body.push(v & 0xff);
  const le = (v: number, bytes: number) => {
    for (let i = 0; i < bytes; i++) u8(Math.floor(v / 256 ** i));
  };
  const define = (local: number, message: number, fields: [number, number, number][]) => {
    u8(0x40 | local);
    u8(0);
    u8(0);
    le(message, 2);
    u8(fields.length);
    fields.flat().forEach(u8);
  };
  const semicircles = (degrees: number) => Math.round((degrees * 2 ** 31) / 180);
  const at = 1_141_000_000;
  define(0, 20, [
    [253, 4, 0x86],
    [0, 4, 0x85],
    [1, 4, 0x85],
  ]);
  for (const [dt, lat] of [
    [0, 10],
    [60, 10.01],
  ] as const) {
    u8(0);
    le(at + dt, 4);
    le(semicircles(lat), 4);
    le(semicircles(20), 4);
  }
  define(1, 18, [
    [2, 4, 0x86],
    [5, 1, 0],
    [9, 4, 0x86],
    [8, 4, 0x86],
    [22, 2, 0x84],
  ]);
  u8(1);
  le(at, 4);
  u8(sport);
  le(111_200, 4);
  le(60_000, 4);
  le(7, 2);
  const header = [
    14,
    16,
    0,
    0,
    body.length,
    0,
    0,
    0,
    ...[...("." + "FIT")].map((c) => c.charCodeAt(0)),
    0,
    0,
  ];
  return new Uint8Array([...header, ...body, 0, 0]);
}

/** A ZIP with one stored or deflated entry per file. */
function zip(files: [string, Uint8Array][]): Uint8Array<ArrayBuffer> {
  const out: number[] = [];
  const list: number[] = [];
  const le = (to: number[], v: number, bytes: number) => {
    for (let i = 0; i < bytes; i++) to.push(Math.floor(v / 256 ** i) & 0xff);
  };
  for (const [name, data] of files) {
    const packed = deflateRawSync(data);
    const at = out.length;
    const fields = (to: number[]) => {
      le(to, 0, 2);
      le(to, 8, 2);
      le(to, 0, 8);
      le(to, packed.length, 4);
      le(to, data.length, 4);
      le(to, name.length, 2);
      le(to, 0, 2);
    };
    le(out, 0x04034b50, 4);
    le(out, 20, 2);
    fields(out);
    out.push(...Buffer.from(name), ...packed);
    le(list, 0x02014b50, 4);
    le(list, 20, 2);
    le(list, 20, 2);
    fields(list);
    le(list, 0, 10);
    le(list, at, 4);
    list.push(...Buffer.from(name));
  }
  const offset = out.length;
  out.push(...list);
  le(out, 0x06054b50, 4);
  le(out, 0, 4);
  le(out, files.length, 2);
  le(out, files.length, 2);
  le(out, list.length, 4);
  le(out, offset, 4);
  le(out, 0, 2);
  return new Uint8Array(out);
}

const bytes = (text: string) => new TextEncoder().encode(text);

describe("activity files", () => {
  it("reads a GPX track", () => {
    const run = parseGpx(GPX);
    expect(run).toMatchObject({ type: "running", day: "2026-03-04", movingS: 80 });
    expect(run?.distanceM).toBeCloseTo(222.4, 0);
    expect(run?.elevationGainM).toBe(7);
    expect(decodePolyline(run?.shape ?? "")[0]).toEqual([10, 20]);
  });

  it("takes a TCX lap's own distance and time", () => {
    expect(parseTcx(TCX)).toMatchObject({ type: "Biking", distanceM: 3000, movingS: 600 });
  });

  it("reads a FIT session and its records", () => {
    const run = parseFit(fit(1));
    expect(run).toMatchObject({ type: "running", distanceM: 1112, movingS: 60, elevationGainM: 7 });
    expect(decodePolyline(run?.shape ?? "")).toEqual([
      [10, 20],
      [10.01, 20],
    ]);
    expect(parseFit(bytes("not a FIT file at all"))).toBeNull();
  });
});

describe("readFiles", () => {
  it("opens a nested export, takes Strava's types and drops repeats", async () => {
    const inner = zip([["watch.fit", fit(2)]]);
    const archive = zip([
      ["activities.csv", bytes('Activity Type,Filename\n"Walk",activities/1.gpx.gz\n')],
      ["activities/1.gpx.gz", gzipSync(GPX)],
      ["activities/2.tcx", bytes(TCX)],
      ["DI_CONNECT/Uploaded.zip", inner],
      ["photo.jpg", bytes("x")],
    ]);
    const again = new File([GPX], "same-run.gpx");
    const result = await readFiles([new File([archive], "export.zip"), again], () => undefined);
    expect(result.failed).toBe(0);
    expect(result.activities.map((a) => a.type)).toEqual(["cycling", "walk", "Biking"]);
  });

  it("reads quoted CSV cells with line breaks", () => {
    const csv =
      'Activity Name,Activity Type,Filename\n"Long, ""slow""\nrun",Run,activities/9.fit.gz';
    expect([...stravaTypes(csv)]).toEqual([
      ["9.fit.gz", { type: "Run", name: 'Long, "slow"\nrun' }],
    ]);
  });
});

describe("shapes and Strava", () => {
  it("encodes Google's own example and thins a straight line to its ends", () => {
    expect(
      encodePolyline([
        [38.5, -120.2],
        [40.7, -120.95],
        [43.252, -126.453],
      ]),
    ).toBe("_p~iF~ps|U_ulLnnqC_mqNvxq`@");
    const line = Array.from({ length: 50 }, (_, i) => [10 + i / 1000, 20] as const);
    expect(simplify(line)).toHaveLength(2);
  });

  it("turns a Strava activity into a recap one", () => {
    expect(
      fromStrava({
        start_date_local: "2026-05-01T06:00:00Z",
        sport_type: "MountainBikeRide",
        distance: 100,
        map: { summary_polyline: null },
      }),
    ).toMatchObject({ day: "2026-05-01", type: "mountainbikeride", shape: "", race: false });
  });

  it("keeps a Strava race's name and says it was one", () => {
    expect(
      fromStrava({
        start_date_local: "2026-01-18T06:00:00Z",
        name: "Harbour Half",
        workout_type: 1,
      }),
    ).toMatchObject({ name: "Harbour Half", race: true });
  });
});
