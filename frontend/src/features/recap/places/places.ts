// Which city an activity started in, worked out in the browser from a list of cities that
// comes with the page (GeoNames, CC BY 4.0; made by `scripts/recap-places.py`). The list is
// fetched whole and only when a style that shows places is picked, so no route, start or
// question about one ever leaves the browser.
import citiesUrl from "@/features/recap/places/cities.txt?url";

export interface Place {
  name: string;
  /** ISO 3166 code, such as "QA". */
  country: string;
}

/** The cities, sorted by latitude, as parallel columns. */
export interface Places {
  lat: Float64Array;
  lon: Float64Array;
  people: Float64Array;
  places: Place[];
}

/** One city per line: lat*100, lon*100, country, thousands of people, name. */
export function parsePlaces(text: string): Places {
  const lines = text.split("\n").filter((line) => line.length > 0);
  const lat = new Float64Array(lines.length);
  const lon = new Float64Array(lines.length);
  const people = new Float64Array(lines.length);
  const places: Place[] = [];
  lines.forEach((line, i) => {
    const [a = "0", b = "0", country = "", k = "1", name = ""] = line.split("\t");
    lat[i] = Number(a) / 100;
    lon[i] = Number(b) / 100;
    people[i] = Number(k);
    places.push({ name, country });
  });
  return { lat, lon, people, places };
}

let loading: Promise<Places> | null = null;

/** The list, fetched once per page. */
export function loadPlaces(): Promise<Places> {
  loading ??= fetch(citiesUrl)
    .then((response) => {
      if (!response.ok) throw new Error(`The list of places did not load (${response.status})`);
      return response.text();
    })
    .then(parsePlaces)
    .catch((error: unknown) => {
      loading = null;
      throw error;
    });
  return loading;
}

const KM_PER_DEGREE = 111.32;
/** A big city a little further off names a place better than a small one next door. */
const NEAR_KM = 30;
/** Further than this from any city, the start is out in the wild: still named, as "near". */
const FAR_KM = 150;

function firstAtOrAbove(values: Float64Array, value: number): number {
  let [low, high] = [0, values.length];
  while (low < high) {
    const middle = (low + high) >> 1;
    if ((values[middle] ?? 0) < value) low = middle + 1;
    else high = middle;
  }
  return low;
}

export interface Found extends Place {
  km: number;
}

/**
 * The city a start belongs to. Within `NEAR_KM` the pick leans to the bigger city (a run in
 * Doha's suburbs is in Doha); further out, the nearest one within `FAR_KM`.
 */
export function placeOf(list: Places, lat: number, lon: number): Found | null {
  const across = Math.max(0.05, Math.cos((lat * Math.PI) / 180));
  const look = (km: number) => {
    const span = km / KM_PER_DEGREE;
    const from = firstAtOrAbove(list.lat, lat - span);
    const to = firstAtOrAbove(list.lat, lat + span);
    const found: { i: number; km: number }[] = [];
    for (let i = from; i < to; i++) {
      let dLon = Math.abs((list.lon[i] ?? 0) - lon);
      if (dLon > 180) dLon = 360 - dLon;
      const d = Math.hypot((list.lat[i] ?? 0) - lat, dLon * across) * KM_PER_DEGREE;
      if (d <= km) found.push({ i, km: d });
    }
    return found;
  };
  const near = look(NEAR_KM);
  const pick = near.length
    ? near.reduce((best, c) => (score(list, c) > score(list, best) ? c : best))
    : look(FAR_KM).reduce<{ i: number; km: number } | null>(
        (best, c) => (best === null || c.km < best.km ? c : best),
        null,
      );
  if (!pick) return null;
  const place = list.places[pick.i];
  return place ? { ...place, km: pick.km } : null;
}

const score = (list: Places, c: { i: number; km: number }) =>
  (list.people[c.i] ?? 1) / (1 + c.km / 3) ** 2;

/** "QA" as "Qatar", in English, by the browser's own list of names. */
export function countryName(code: string): string {
  try {
    return new Intl.DisplayNames(["en"], { type: "region" }).of(code) ?? code;
  } catch {
    return code;
  }
}

export const PLACES_CREDIT = "Place names from GeoNames (geonames.org), CC BY 4.0.";
