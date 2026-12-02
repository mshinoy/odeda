import { useQuery } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryClient";
import type { components } from "@/api/schema";

export type Watches = components["schemas"]["Watches"];

/** The watches behind the history, and the days a newer one took over. */
export function useWatches() {
  return useQuery({
    queryKey: queryKeys.watches,
    queryFn: async () => unwrap(await api.GET("/api/watches")),
    staleTime: 5 * 60_000,
  });
}
