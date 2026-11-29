import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toActivityGaps, type ActivityGap } from "@/api/adapters";
import { api, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryClient";

/**
 * Where the watch paused and resumed somewhere else, and a guess at the path in between.
 * Empty for most activities. Cached for the session, like the samples it comes from.
 */
export function useActivityGaps(id: string, enabled: boolean) {
  return useQuery({
    queryKey: queryKeys.gaps(id),
    queryFn: async (): Promise<ActivityGap[]> =>
      toActivityGaps(
        unwrap(
          await api.GET("/api/activities/{activity_id}/gaps", {
            params: { path: { activity_id: id } },
          }),
        ),
      ),
    enabled,
    staleTime: Infinity,
  });
}

/** Keeps the owner's own path across one gap, and the gap list with it. */
export function useSaveGapPath(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (draw: { beforeElapsedS: number; points: [number, number][] }) =>
      unwrap(
        await api.PUT("/api/activities/{activity_id}/gaps/path", {
          params: { path: { activity_id: id } },
          // Waypoints go as [lat, lon]; the map holds [lon, lat].
          body: {
            before_elapsed_s: draw.beforeElapsedS,
            points: draw.points.map(([lon, lat]): [number, number] => [lat, lon]),
          },
        }),
      ),
    onSuccess: (raw) => client.setQueryData(queryKeys.gaps(id), toActivityGaps(raw)),
  });
}

/** Removes the owner's drawn path; the estimate from other activities, if any, returns. */
export function useClearGapPath(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (beforeElapsedS: number) =>
      unwrap(
        await api.DELETE("/api/activities/{activity_id}/gaps/path", {
          params: { path: { activity_id: id }, query: { before_elapsed_s: beforeElapsedS } },
        }),
      ),
    onSuccess: (raw) => client.setQueryData(queryKeys.gaps(id), toActivityGaps(raw)),
  });
}
