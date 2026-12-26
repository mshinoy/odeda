// The world's land, coarsely (Natural Earth 1:110m, public domain; made by
// `scripts/recap-land.py`), for the globe the Dial turns between places. Fetched with the
// cities, only when a style that names places is picked.
import landUrl from "@/features/recap/places/land.txt?url";
import type { Point } from "@/features/recap/recapModel";

/** Rings of [lat, lon]. */
export type Land = Point[][];

export function parseLand(text: string): Land {
  return text
    .split("\n")
    .filter((line) => line.length > 0)
    .map((line) => {
      const values = line.split(" ").map(Number);
      const ring: Point[] = [];
      for (let i = 0; i + 1 < values.length; i += 2)
        ring.push([(values[i + 1] ?? 0) / 10, (values[i] ?? 0) / 10]);
      return ring;
    });
}

let land: Land | null = null;
let loading: Promise<Land> | null = null;

/** The land once loaded, for drawing; null until then. */
export const loadedLand = () => land;

export function loadLand(): Promise<Land> {
  loading ??= fetch(landUrl)
    .then((response) => {
      if (!response.ok) throw new Error(`The world map did not load (${response.status})`);
      return response.text();
    })
    .then((text) => (land = parseLand(text)))
    .catch((error: unknown) => {
      loading = null;
      throw error;
    });
  return loading;
}
