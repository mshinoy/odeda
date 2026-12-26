// Reads whatever was dropped on the page (single activity files, or a whole Strava or Garmin
// export) into activities. It all happens here in the browser; nothing is sent anywhere.
import { parseFit } from "@/features/recap/files/fit";
import type { FileActivity } from "@/features/recap/files/track";
import { parseGpx, parseTcx } from "@/features/recap/files/xml";
import { inflate, zipEntries } from "@/features/recap/files/zip";

interface Source {
  name: string;
  read(): Promise<Uint8Array<ArrayBuffer>>;
}

export interface ReadResult {
  activities: FileActivity[];
  /** Activity files that could not be read. */
  failed: number;
}

/** Two recordings starting within this are one activity, uploaded twice. */
const SAME_START_S = 60;

const isActivity = (name: string) => /\.(fit|gpx|tcx)(\.gz)?$/i.test(name);
const isZip = (name: string) => /\.zip$/i.test(name);

/** Splits one CSV into rows of cells, quoted cells and their line breaks included. */
export function csvRows(text: string): string[][] {
  const rows: string[][] = [[]];
  let cell = "";
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') cell += text[++i];
      else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"') quoted = true;
    else if (c === "," || c === "\n") {
      rows.at(-1)?.push(cell.replace(/\r$/, ""));
      cell = "";
      if (c === "\n") rows.push([]);
    } else cell += c;
  }
  if (cell) rows.at(-1)?.push(cell);
  return rows.filter((row) => row.length > 0);
}

export interface StravaRow {
  type: string;
  name: string;
}

/** A Strava export names each activity's type in `activities.csv`, not always in its file,
 * and its name only there. */
export function stravaTypes(csv: string): Map<string, StravaRow> {
  const [head = [], ...rows] = csvRows(csv);
  const type = head.indexOf("Activity Type");
  const file = head.indexOf("Filename");
  const title = head.indexOf("Activity Name");
  if (type < 0 || file < 0) return new Map();
  return new Map(
    rows.flatMap((row) => {
      const name = row[file]?.split("/").at(-1);
      return name ? [[name, { type: row[type] ?? "", name: row[title] ?? "" }] as const] : [];
    }),
  );
}

/** The activity files in `sources`, looking inside zips, as Garmin nests them. */
async function collect(sources: Source[], types: Map<string, StravaRow>): Promise<Source[]> {
  const found: Source[] = [];
  for (const source of sources) {
    if (isZip(source.name)) {
      const blob = new Blob([await source.read()]);
      found.push(...(await collect(await zipEntries(blob), types)));
    } else if (/(^|\/)activities\.csv$/i.test(source.name)) {
      const csv = new TextDecoder().decode(await source.read());
      for (const [name, row] of stravaTypes(csv)) types.set(name, row);
    } else if (isActivity(source.name)) found.push(source);
  }
  return found;
}

async function parse(source: Source): Promise<FileActivity | null> {
  let bytes = await source.read();
  let name = source.name.toLowerCase();
  if (name.endsWith(".gz")) {
    bytes = await inflate(new Blob([bytes]), "gzip");
    name = name.slice(0, -3);
  }
  if (name.endsWith(".fit")) return parseFit(bytes);
  // Strava's TCX files start with spaces before the XML declaration.
  const text = new TextDecoder().decode(bytes);
  return name.endsWith(".gpx") ? parseGpx(text) : parseTcx(text);
}

export async function readFiles(
  files: readonly File[],
  onProgress: (done: number, total: number) => void,
): Promise<ReadResult> {
  const types = new Map<string, StravaRow>();
  const sources: Source[] = [];
  for (const file of files) {
    // A top-level zip is opened from the File itself, so a large one is not copied first.
    if (isZip(file.name)) sources.push(...(await collect(await zipEntries(file), types)));
    else
      sources.push(
        ...(await collect(
          [{ name: file.name, read: async () => new Uint8Array(await file.arrayBuffer()) }],
          types,
        )),
      );
  }
  const activities: FileActivity[] = [];
  let failed = 0;
  for (const [i, source] of sources.entries()) {
    try {
      const activity = await parse(source);
      if (activity) {
        const row = types.get(source.name.split("/").at(-1) ?? "");
        activities.push(
          row
            ? { ...activity, type: row.type.toLowerCase() || activity.type, name: row.name }
            : activity,
        );
      }
    } catch {
      failed += 1;
    }
    onProgress(i + 1, sources.length);
    if (i % 10 === 9) await new Promise((resolve) => setTimeout(resolve, 0));
  }
  activities.sort((a, b) => a.startS - b.startS);
  return {
    activities: activities.filter(
      (a, i) => i === 0 || a.startS - (activities[i - 1]?.startS ?? 0) > SAME_START_S,
    ),
    failed,
  };
}
