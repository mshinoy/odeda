// Real maps under the dial, on unless the viewer turns them off: a few Mapbox static images per
// place, a wide one under everything it shows and sharper ones for its closer views, each
// centred to about a kilometre. All are fetched before the video plays or is saved. Without a
// Mapbox token, or for an image that fails, the dial draws its own plain lines instead.
import type { Theme } from "@/design/tokens";
import { CLOSE_MIN_M, degrees, dialOf, frame, type Dial } from "@/features/recap/dial";
import type { Point, RecapModel } from "@/features/recap/recapModel";
import { mercator } from "@/features/recap/timeline";
import { mapEnv, providerFor, staticBasemapStyle, type MapEnv } from "@/map/basemap";

const STATIC_API = "https://api.mapbox.com/styles/v1";
/** Logical pixels per side; requested at twice that, so 1600 real pixels. */
const SIDE_PX = 800;
const EARTH_M = 6_378_137;
/** The disc in the video is about this many pixels across. */
const DISC_PX = 800;
/** An image is sharp enough for a view while it covers at most this many times the view's
 * width: about one image pixel for every pixel of the disc. */
const SHARP = (2 * SIDE_PX) / DISC_PX;
/** A sharper image takes in a little more than the view that asked for it, for its neighbours. */
const SPAN = 1.3;
/** At most this many images for one video, beyond the one per place, to keep cost and phone
 * memory in hand; past it, the closest views use a wider image, a little softer. */
const MAX_EXTRA = 8;

export interface Tile {
  image: HTMLImageElement;
  /** Where its middle is on the Mercator plane, and half its side. */
  x: number;
  y: number;
  half: number;
}

export interface TileRequest {
  url: string;
  x: number;
  y: number;
  half: number;
  place: number;
}

type View = { x: number; y: number; half: number };

/** Whether real maps can be offered here at all. */
export const tilesAvailable = (env: MapEnv = mapEnv) => providerFor(env) === "mapbox";

/** The image round a point: its URL and the square of the plane it covers. */
export function tileRequest(
  centre: Point,
  half: number,
  theme: Theme,
  env: MapEnv = mapEnv,
): Omit<TileRequest, "place"> {
  // A kilometre or so of rounding: enough to make the image, no closer to a front door.
  const lat = Math.round(centre[0] * 100) / 100;
  const lon = Math.round(centre[1] * 100) / 100;
  const [x, y] = mercator([lat, lon]);
  const [wantX, wantY] = mercator(centre);
  // Big enough for what was asked, wherever the rounding moved the middle.
  const reach = half + Math.hypot(x - wantX, y - wantY);
  const metresPerPixel = (2 * reach) / SIDE_PX;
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

const covers = (tile: View, view: View) =>
  Math.abs(tile.x - view.x) + view.half <= tile.half * 1.001 &&
  Math.abs(tile.y - view.y) + view.half <= tile.half * 1.001;

/** Every image a dial needs: one wide one per place, then sharper ones for its close views. */
export function planTiles(dial: Dial, theme: Theme, env: MapEnv = mapEnv): TileRequest[] {
  const plan: TileRequest[] = dial.places.map((place, i) => ({
    ...tileRequest(place.cover.centre, place.cover.half, theme, env),
    place: i,
  }));
  const wanted: { place: number; view: View }[] = [];
  dial.views.forEach((view, i) => {
    const place = dial.placeOf[i] ?? -1;
    if (view && place >= 0) wanted.push({ place, view });
  });
  const biggest = dial.biggest === null ? null : dial.routes[dial.biggest];
  if (dial.biggest !== null && biggest) {
    const place = dial.placeOf[dial.biggest] ?? -1;
    if (place >= 0) wanted.push({ place, view: frame([biggest], CLOSE_MIN_M / 2) });
  }
  // The closest views first: they are the ones a wide image blurs.
  wanted.sort((a, b) => a.view.half - b.view.half);
  let extra = 0;
  for (const { place, view } of wanted) {
    if (extra >= MAX_EXTRA) break;
    const sharp = plan.some(
      (t) => t.place === place && covers(t, view) && t.half <= SHARP * view.half,
    );
    if (sharp) continue;
    plan.push({ ...tileRequest(degrees(view.x, view.y), view.half * SPAN, theme, env), place });
    extra += 1;
  }
  return plan;
}

/** The image to draw under a view: the sharpest that covers it, else the widest there is. */
export function tileFor(tiles: readonly Tile[] | undefined, view: View): Tile | undefined {
  if (!tiles?.length) return undefined;
  let best: Tile | undefined;
  let widest: Tile | undefined;
  for (const tile of tiles) {
    if (!widest || tile.half > widest.half) widest = tile;
    if (covers(tile, view) && (!best || tile.half < best.half)) best = tile;
  }
  return best ?? widest;
}

const loaded = new WeakMap<RecapModel, Map<string, Tile[][]>>();

/** The images already fetched for a model and theme, by place. */
export function tilesFor(model: RecapModel, theme: Theme): Tile[][] | undefined {
  return loaded.get(model)?.get(theme);
}

const loading = new WeakMap<RecapModel, Map<string, Promise<void>>>();

/** Fetches and decodes every image before anything is drawn; one that fails is left out. */
export function loadTiles(model: RecapModel, theme: Theme): Promise<void> {
  if (!tilesAvailable() || tilesFor(model, theme)) return Promise.resolve();
  const pending = loading.get(model)?.get(theme);
  if (pending) return pending;
  const dial = dialOf(model);
  const job = Promise.all(
    planTiles(dial, theme).map(async (request) => {
      const image = new Image();
      // Drawn into the video's canvas, which must stay readable to be saved.
      image.crossOrigin = "anonymous";
      image.src = request.url;
      try {
        await image.decode();
        return { request, image };
      } catch {
        return null;
      }
    }),
  ).then((done) => {
    const byPlace: Tile[][] = dial.places.map(() => []);
    for (const d of done)
      if (d)
        byPlace[d.request.place]?.push({
          image: d.image,
          x: d.request.x,
          y: d.request.y,
          half: d.request.half,
        });
    const byTheme = loaded.get(model) ?? new Map<string, Tile[][]>();
    byTheme.set(theme, byPlace);
    loaded.set(model, byTheme);
  });
  const jobs = loading.get(model) ?? new Map<string, Promise<void>>();
  jobs.set(theme, job);
  loading.set(model, jobs);
  return job;
}

export const MAP_CREDIT = "Map © Mapbox © OpenStreetMap";

/** What real maps send, for this install. They are on unless turned off. */
export function mapsNotice(env: MapEnv = mapEnv): string {
  const proxied = env.mapboxProxy !== "";
  return proxied
    ? "The maps come from Mapbox through this site's server, which sends Mapbox the areas your routes cover, each rounded to about a kilometre, but not your IP address. The server does not log these requests; like every request to this site, they pass through Cloudflare on the way. Turn the maps off and your routes are drawn on plain lines, with nothing sent anywhere."
    : "Your browser fetches the maps from Mapbox, which sends Mapbox the areas your routes cover, each rounded to about a kilometre, and your IP address. Turn the maps off and your routes are drawn on plain lines, with nothing sent anywhere.";
}
