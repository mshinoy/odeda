import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import type { components } from "@/api/schema";

type Schemas = components["schemas"];

export type RacePlace = Schemas["RacePlace"];
export type RacePlaceInput = Schemas["RacePlaceRequest"];
export type RacePlaceMatch = Schemas["RacePlaceMatch"];

export const racePlaceKey = ["race", "place"] as const;

/** Where the goal race is run, as the app reads it, with where each part came from. */
export function useRacePlace() {
  return useQuery({
    queryKey: racePlaceKey,
    queryFn: async () => unwrap(await api.GET("/api/race/place")),
  });
}

/** Save the race location. The weather card, calendar reads and FIT imports follow it, so
 * everything is refetched. */
export function useSaveRacePlace() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: RacePlaceInput) => unwrap(await api.PUT("/api/race/place", { body })),
    onSuccess: () => client.invalidateQueries(),
  });
}

/** Places matching a name, from the open geocoder. Only the typed name leaves the machine. */
export function useLookupRacePlace() {
  return useMutation({
    mutationFn: async (q: string) =>
      unwrap(await api.GET("/api/race/place/lookup", { params: { query: { q } } })),
  });
}
