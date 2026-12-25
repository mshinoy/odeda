// Real maps under the dial, only when the viewer turns them on: one Mapbox static image per
// place, centred on the place rounded to about a kilometre. Without a Mapbox token, or if an
// image fails, the dial draws its own plain lines instead.
import type { Theme } from "@/design/tokens";
import { dialOf, type DialPlace } from "@/features/recap/dial";
import type { RecapModel } from "@/features/recap/recapModel";
import { mercator } from "@/features/recap/timeline";
import { mapEnv, providerFor, staticBasemapStyle, type MapEnv } from "@/map/basemap";

const STATIC_API = "https://api.mapbox.com/styles/v1";
/** Logical pixels per side; requested at twice that. */
const SIDE_PX = 640;
const EARTH_M = 6_378_137;

export interface Tile {
  image: HTMLImageElement;
  /** Where its middle is on the Mercator plane, and half its side. */
  x: number;
  y: number;
  half: number;
}

/** Whether real maps can be offered here at all. */
export const tilesAvailable = (env: MapEnv = mapEnv) => providerFor(env) === "mapbox";

/** The image for a place: its URL and the square of the plane it covers. */
export function tileRequest(place: DialPlace, theme: Theme, env: MapEnv = mapEnv) {
  // A kilometre or so of rounding: enough to make the image, no closer to a front door.
  const cover = place.cover;
  const lat = Math.round(cover.centre[0] * 100) / 100;
  const lon = Math.round(cover.centre[1] * 100) / 100;
  const [x, y] = mercator([lat, lon]);
  // Big enough for every view of the place, wherever the rounding moved the middle.
  const half = cover.half + Math.hypot(x - cover.x, y - cover.y);
  const metresPerPixel = (2 * half) / SIDE_PX;
  const zoom = Math.max(
    0,
    Math.min(20, Math.log2((2 * Math.PI * EARTH_M) / (512 * metresPerPixel))),
  );
  // Mapbox draws whole zoom levels' worth of detail at a fraction too; what it covers follows.
  const covered = (SIDE_PX * (2 * Math.PI * EARTH_M)) / (512 * 2 ** zoom) / 2;
  const style = staticBasemapStyle(theme).replace(/^mapbox:\/\/styles\//, "");
  const query = new URLSearchParams({ logo: "false", attribution: "false" });
  const base = env.mapboxProxy !== "" ? `${env.mapboxProxy}/api/styles/v1` : STATIC_API;
  if (env.mapboxProxy === "") query.set("access_token", env.mapboxToken);
  const at = `${lon.toFixed(2)},${lat.toFixed(2)},${zoom.toFixed(2)},0`;
  return {
    url: `${base}/${style}/static/${at}/${SIDE_PX}x${SIDE_PX}@2x?${query.toString()}`,
    x,
    y,
    half: covered,
  };
}

const loaded = new WeakMap<RecapModel, Map<string, (Tile | null)[]>>();

/** The tiles already fetched for a model and theme, by place. */
export function tilesFor(model: RecapModel, theme: Theme): (Tile | null)[] | undefined {
  return loaded.get(model)?.get(theme);
}

/** Fetches every place's image; a place whose image fails is drawn without one. */
export async function loadTiles(model: RecapModel, theme: Theme): Promise<void> {
  if (!tilesAvailable() || tilesFor(model, theme)) return;
  const places = dialOf(model).places;
  const tiles = await Promise.all(
    places.map(async (place): Promise<Tile | null> => {
      const request = tileRequest(place, theme);
      const image = new Image();
      // Drawn into the video's canvas, which must stay readable to be saved.
      image.crossOrigin = "anonymous";
      image.src = request.url;
      try {
        await image.decode();
        return { image, x: request.x, y: request.y, half: request.half };
      } catch {
        return null;
      }
    }),
  );
  const byTheme = loaded.get(model) ?? new Map<string, (Tile | null)[]>();
  byTheme.set(theme, tiles);
  loaded.set(model, byTheme);
}

export const MAP_CREDIT = "Map © Mapbox © OpenStreetMap";

/** What turning maps on sends, for this install. */
export function mapsNotice(env: MapEnv = mapEnv): string {
  const proxied = env.mapboxProxy !== "";
  return proxied
    ? "On: the map round each place is fetched from Mapbox through this site's server. That sends the middle of each place, to about a kilometre, which the server's visit log keeps for about 90 days. Mapbox does not see your IP address. Off: your routes on plain lines, and nothing leaves your browser."
    : "On: your browser fetches the map round each place from Mapbox, which sends Mapbox the middle of each place, to about a kilometre, and your IP address. Off: your routes on plain lines, and nothing leaves your browser.";
}
