import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import type { components } from "@/api/schema";

export type RaceWeather = components["schemas"]["RaceWeather"];

/**
 * Race-morning weather, typical for the date or the forecast once it is in reach, and what the
 * owner's heat curve says it adds. Read from a kept copy, so it is cheap and held a while.
 */
export function useRaceWeather() {
  return useQuery({
    queryKey: ["race", "weather"] as const,
    staleTime: 10 * 60 * 1000,
    queryFn: async () => unwrap(await api.GET("/api/race/weather")),
  });
}
