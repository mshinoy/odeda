import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { toRecap } from "@/api/adapters";
import { api, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryClient";

/** A year's activities and route shapes; `null` asks for the latest year with data. */
export function useRecap(year: number | null) {
  return useQuery({
    queryKey: queryKeys.recap(year),
    queryFn: async () =>
      toRecap(unwrap(await api.GET("/api/recap", { params: { query: year ? { year } : {} } }))),
    placeholderData: keepPreviousData,
  });
}
