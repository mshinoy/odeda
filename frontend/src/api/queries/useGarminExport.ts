// Garmin's "Export Your Data" ZIP, uploaded through the app. The file is sent as the raw
// request body (hundreds of MB, so not multipart and not read into memory); the server
// reads it in the background and this polls how far it has got.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useState } from "react";
import { api, ApiError, detailMessage, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryClient";
import type { components } from "@/api/schema";

export type GarminExportStatus = components["schemas"]["GarminExportStatus"];

export function useGarminExportStatus() {
  return useQuery({
    queryKey: queryKeys.garminExportStatus,
    queryFn: async () => unwrap(await api.GET("/api/import/garmin-export/status")),
    // Fast while it reads, still otherwise.
    refetchInterval: (query) => (query.state.data?.state === "running" ? 1000 : false),
  });
}

/**
 * `fetch` cannot report how much of an upload has left, so this one request is an
 * XMLHttpRequest. `onProgress` gets a fraction from 0 to 1 while the bytes go up.
 */
export function sendGarminExport(
  file: File,
  onProgress: (fraction: number) => void,
): Promise<GarminExportStatus> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("PUT", `/api/import/garmin-export?filename=${encodeURIComponent(file.name)}`);
    request.responseType = "json";
    request.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    request.onerror = () => reject(new Error("The upload was interrupted. Check the connection and try again."));
    request.onload = () => {
      if (request.status >= 200 && request.status < 300) resolve(request.response as GarminExportStatus);
      else reject(new ApiError(request.status, request.response ?? detailMessage(request.response)));
    };
    request.send(file);
  });
}

/** The upload as a unit: sends, tracks the bytes going up, then lets the status take over. */
export function useGarminExportUpload() {
  const client = useQueryClient();
  const [fraction, setFraction] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const upload = useCallback(
    async (file: File) => {
      setError(null);
      setFraction(0);
      try {
        await sendGarminExport(file, setFraction);
        await client.invalidateQueries({ queryKey: queryKeys.garminExportStatus });
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "The upload failed.");
      } finally {
        setFraction(null);
      }
    },
    [client],
  );

  return { upload, uploading: fraction !== null, fraction, error };
}

/** Data changed under every page once an import has finished. */
export function useRefreshAfterImport(state: GarminExportStatus["state"] | undefined) {
  const client = useQueryClient();
  const [seen, setSeen] = useState(state);
  if (state !== seen) {
    setSeen(state);
    if (seen === "running" && state === "done") void client.invalidateQueries();
  }
}
