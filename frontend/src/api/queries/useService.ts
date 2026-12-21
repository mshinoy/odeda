import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryClient";
import type { components } from "@/api/schema";

type Schemas = components["schemas"];

export type ServiceItem = Schemas["ServiceItem"];
export type ServiceLogEntry = Schemas["ServiceLogEntry"];
export type ServiceOverview = Schemas["ServiceOverview"];
export type ServiceDueItem = Schemas["ServiceDueItem"];
export type ServiceItemWrite = Schemas["ServiceItemRequest"];
export type ServiceDoneWrite = Schemas["ServiceDoneRequest"];
export type ServiceLogWrite = Schemas["ServiceLogRequest"];

/** One gear item's service items (worst first) and its log. */
export function useService(gearId: number) {
  return useQuery({
    queryKey: queryKeys.service(gearId),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/gear/{gear_id}/service", { params: { path: { gear_id: gearId } } }),
      ),
  });
}

/** Everything due or close to it on gear in use: the Today card and the Gear badges. */
export function useServiceDue() {
  return useQuery({
    queryKey: queryKeys.serviceDue,
    queryFn: async () => unwrap(await api.GET("/api/service/due")),
  });
}

/** A service change moves the item list, the due list and the gear page's badges. */
function useRefresh() {
  const client = useQueryClient();
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: queryKeys.serviceAll }),
      client.invalidateQueries({ queryKey: queryKeys.gear }),
    ]);
}

export function useCreateServiceItem(gearId: number) {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (body: ServiceItemWrite) =>
      unwrap(
        await api.POST("/api/gear/{gear_id}/service/items", {
          params: { path: { gear_id: gearId } },
          body,
        }),
      ),
    onSuccess: refresh,
  });
}

export function useUpdateServiceItem(itemId: number) {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (body: ServiceItemWrite) =>
      unwrap(
        await api.PATCH("/api/service/items/{item_id}", {
          params: { path: { item_id: itemId } },
          body,
        }),
      ),
    onSuccess: refresh,
  });
}

export function useDeleteServiceItem() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (itemId: number) =>
      unwrap(
        await api.DELETE("/api/service/items/{item_id}", { params: { path: { item_id: itemId } } }),
      ),
    onSuccess: refresh,
  });
}

export function useServiceDone(itemId: number) {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (body: ServiceDoneWrite) =>
      unwrap(
        await api.POST("/api/service/items/{item_id}/done", {
          params: { path: { item_id: itemId } },
          body,
        }),
      ),
    onSuccess: refresh,
  });
}

export function useServiceLog(gearId: number) {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (body: ServiceLogWrite) =>
      unwrap(
        await api.POST("/api/gear/{gear_id}/service/log", {
          params: { path: { gear_id: gearId } },
          body,
        }),
      ),
    onSuccess: refresh,
  });
}

export function useDeleteServiceLog() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (logId: number) =>
      unwrap(
        await api.DELETE("/api/service/log/{log_id}", { params: { path: { log_id: logId } } }),
      ),
    onSuccess: refresh,
  });
}

/** Offers the template's items the gear lacks; nothing is created until it is asked for. */
export function useApplyServiceTemplate(gearId: number) {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (template: string) =>
      unwrap(
        await api.POST("/api/gear/{gear_id}/service/template", {
          params: { path: { gear_id: gearId } },
          body: { template },
        }),
      ),
    onSuccess: refresh,
  });
}
