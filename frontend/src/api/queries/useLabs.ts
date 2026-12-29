import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryClient";
import type { components } from "@/api/schema";

type Schemas = components["schemas"];

export type Labs = Schemas["Labs"];
export type LabTest = Schemas["LabTest"];
export type LabResult = Schemas["LabResult"];
export type LabReport = Schemas["LabReport"];
export type LabResultWrite = Schemas["LabResultRequest"];
export type LabTargetWrite = Schemas["LabTargetRequest"];

/** Every test with its history, and the report files. */
export function useLabs() {
  return useQuery({
    queryKey: queryKeys.labs,
    queryFn: async () => unwrap(await api.GET("/api/labs")),
  });
}

function useRefresh() {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: queryKeys.labs });
}

export function useImportLabs() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (file: File) =>
      unwrap(await api.POST("/api/labs/import", { body: { content: await file.text() } })),
    onSuccess: refresh,
  });
}

export function useSaveLabResult() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (body: LabResultWrite) =>
      unwrap(await api.POST("/api/labs/results", { body })),
    onSuccess: refresh,
  });
}

export function useDeleteLabResult() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (id: number) =>
      unwrap(
        await api.DELETE("/api/labs/results/{result_id}", { params: { path: { result_id: id } } }),
      ),
    onSuccess: refresh,
  });
}

export function useSetLabTarget() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (body: LabTargetWrite) =>
      unwrap(await api.PUT("/api/labs/targets", { body })),
    onSuccess: refresh,
  });
}

export function useClearLabTarget() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (test: string) =>
      unwrap(await api.DELETE("/api/labs/targets", { params: { query: { test } } })),
    onSuccess: refresh,
  });
}

export function reportUrl(id: number): string {
  return `/api/labs/reports/${id}`;
}

/** The report is the raw request body, so this one call is a plain `fetch`. */
export function useAddLabReport() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async ({ day, file }: { day: string; file: File }) => {
      const query = new URLSearchParams({ day, filename: file.name });
      const response = await fetch(`/api/labs/reports?${query.toString()}`, {
        method: "PUT",
        body: file,
      });
      if (!response.ok) {
        const body: unknown = await response.json().catch(() => null);
        throw new ApiError(response.status, body);
      }
    },
    onSuccess: refresh,
  });
}

export function useDeleteLabReport() {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (id: number) =>
      unwrap(
        await api.DELETE("/api/labs/reports/{report_id}", { params: { path: { report_id: id } } }),
      ),
    onSuccess: refresh,
  });
}
