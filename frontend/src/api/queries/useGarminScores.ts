import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryClient";
import type { components } from "@/api/schema";

export type GarminScores = components["schemas"]["GarminScoresView"];

/** Garmin's own scores next to Odeda's. */
export function useGarminScores() {
  return useQuery({
    queryKey: queryKeys.garminScores,
    queryFn: async () => unwrap(await api.GET("/api/garmin-scores")),
  });
}
