// Signing in with Strava. The server's only part is swapping the one-time code for a token,
// which needs the app's secret; the browser then reads the list itself, and the access is
// given back as soon as the list is in.
import type { RecapActivity } from "@/api/adapters";

const AUTHORIZE = "https://www.strava.com/oauth/authorize";
const ACTIVITIES = "https://www.strava.com/api/v3/athlete/activities";
const STATE_KEY = "odeda-strava-state";
const PAGE = 200;

export interface StravaActivity {
  start_date_local: string;
  name?: string;
  /** 1 is a run race, 11 a ride race. */
  workout_type?: number | null;
  sport_type?: string;
  type?: string;
  distance?: number;
  moving_time?: number;
  total_elevation_gain?: number;
  map?: { summary_polyline?: string | null } | null;
}

export function fromStrava(a: StravaActivity): RecapActivity {
  return {
    day: a.start_date_local.slice(0, 10),
    // "MountainBikeRide" reads as a type key once lower-cased.
    type: (a.sport_type ?? a.type ?? "other").toLowerCase(),
    distanceM: a.distance ?? 0,
    movingS: a.moving_time ?? 0,
    elevationGainM: a.total_elevation_gain ?? 0,
    shape: a.map?.summary_polyline ?? "",
    name: a.name ?? "",
    race: a.workout_type === 1 || a.workout_type === 11,
  };
}

export function authorize(clientId: string, year: number) {
  const state = `${year}.${crypto.randomUUID()}`;
  sessionStorage.setItem(STATE_KEY, state);
  const query = new URLSearchParams({
    client_id: clientId,
    redirect_uri: `${location.origin}${location.pathname}`,
    response_type: "code",
    scope: "activity:read",
    state,
  });
  location.assign(`${AUTHORIZE}?${query}`);
}

/** The code and year Strava came back with, once: the address is cleared straight away. */
export function takeReturn(): { code: string; year: number } | null {
  const query = new URLSearchParams(location.search);
  const code = query.get("code");
  const state = query.get("state");
  if (!code && !query.has("error")) return null;
  const expected = sessionStorage.getItem(STATE_KEY);
  sessionStorage.removeItem(STATE_KEY);
  history.replaceState(null, "", location.pathname);
  if (!code || !state || state !== expected) return null;
  return { code, year: Number(state.split(".")[0]) };
}

const post = (path: string, body: object) =>
  fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export async function fetchYear(code: string, year: number): Promise<RecapActivity[]> {
  const swapped = await post("/api/strava/token", { code });
  if (!swapped.ok) throw new Error("Strava did not accept the sign-in. Please try again.");
  const { access_token: token } = (await swapped.json()) as { access_token: string };
  try {
    const found: StravaActivity[] = [];
    // A day of slack each side: the limits are UTC, the days wanted are the athlete's own.
    const after = Date.UTC(year, 0, 1) / 1000 - 86_400;
    const before = Date.UTC(year + 1, 0, 1) / 1000 + 86_400;
    for (let page = 1; ; page++) {
      const query = new URLSearchParams({
        after: String(after),
        before: String(before),
        per_page: String(PAGE),
        page: String(page),
      });
      const response = await fetch(`${ACTIVITIES}?${query}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) throw new Error(`Strava answered ${response.status}. Try again later.`);
      const batch = (await response.json()) as StravaActivity[];
      found.push(...batch);
      if (batch.length < PAGE) break;
    }
    return found
      .map(fromStrava)
      .filter((a) => a.day.startsWith(String(year)))
      .sort((a, b) => a.day.localeCompare(b.day));
  } finally {
    await post("/api/strava/revoke", { token }).catch(() => undefined);
  }
}
