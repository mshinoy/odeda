import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import type { components } from "@/api/schema";

export type WeatherEffect = components["schemas"]["WeatherEffect"];

/**
 * What heat does to the owner's pace and heart rate, from their own runs. Changes only when
 * a new run's weather arrives, so it is held for a while rather than asked on every page.
 */
export function useWeatherEffect() {
  return useQuery({
    queryKey: ["weather", "effect"] as const,
    staleTime: 5 * 60 * 1000,
    queryFn: async () => unwrap(await api.GET("/api/weather/effect")),
  });
}
