import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, unwrap } from "@/api/client";
import type { components } from "@/api/schema";

export type AssistantConfig = components["schemas"]["AssistantConfig"];
export type AssistantAnswer = components["schemas"]["AssistantAnswer"];
export type AssistantMessage = components["schemas"]["AssistantMessage"];

const KEY = ["assistant", "config"] as const;

/** Which model the assistant talks to, and whether a key is saved. The key itself never comes. */
export function useAssistantConfig() {
  return useQuery({
    queryKey: KEY,
    queryFn: async () => unwrap(await api.GET("/api/assistant/config")),
  });
}

export interface AssistantSettings {
  provider: string;
  baseUrl: string;
  model: string;
  /** null keeps the saved key; "" clears it. */
  apiKey: string | null;
}

export function useSaveAssistantConfig() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (s: AssistantSettings) =>
      unwrap(
        await api.PUT("/api/assistant/config", {
          body: {
            provider: s.provider,
            base_url: s.baseUrl.trim() || null,
            model: s.model,
            api_key: s.apiKey,
          },
        }),
      ),
    onSuccess: (data) => client.setQueryData(KEY, data),
  });
}

/** Ask a question with the conversation so far; the last message is the question. */
export function useAskAssistant() {
  return useMutation({
    mutationFn: async (messages: AssistantMessage[]) =>
      unwrap(await api.POST("/api/assistant/chat", { body: { messages } })),
  });
}
