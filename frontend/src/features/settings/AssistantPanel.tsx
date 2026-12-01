import { useState } from "react";
import {
  useAssistantConfig,
  useSaveAssistantConfig,
  type AssistantConfig,
} from "@/api/queries/useAssistant";
import { NativeSelect } from "@/components/NativeSelect";
import { SectionCard } from "@/components/SectionCard";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { privacyLine } from "@/features/ask/askView";

/**
 * Which model answers on the Ask page. The key is held on the server, in a private file
 * that a backup does not copy; it is typed in here and never shown again.
 */
export function AssistantPanel() {
  const config = useAssistantConfig();
  if (!config.data) return null;
  // Remounted when what is saved changes, so the form starts from it without an effect.
  const c = config.data;
  return <AssistantForm key={`${c.provider}|${c.base_url}|${c.model}`} cfg={c} />;
}

function AssistantForm({ cfg }: { cfg: AssistantConfig }) {
  const save = useSaveAssistantConfig();
  const [provider, setProvider] = useState(cfg.provider || "anthropic");
  const [baseUrl, setBaseUrl] = useState(cfg.base_url);
  const [model, setModel] = useState(cfg.model);
  const [key, setKey] = useState("");

  const preset = cfg.presets.find((p) => p.id === provider);

  return (
    <SectionCard title="Assistant" question="Which model answers when you ask about your data?">
      <form
        className="flex flex-col gap-3 text-sm"
        onSubmit={(e) => {
          e.preventDefault();
          save.mutate(
            { provider, baseUrl, model, apiKey: key === "" ? null : key },
            { onSuccess: () => setKey("") },
          );
        }}
      >
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted-foreground">Provider</span>
          <NativeSelect
            value={provider}
            onChange={(e) => {
              const next = cfg.presets.find((p) => p.id === e.target.value);
              setProvider(e.target.value);
              setBaseUrl(next?.base_url ?? "");
            }}
            className="w-64"
          >
            {cfg.presets.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </NativeSelect>
        </label>
        {preset?.note && <p className="text-muted-foreground text-xs">{preset.note}</p>}
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted-foreground">Address</span>
          <Input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} className="max-w-md" />
        </label>
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted-foreground">Model, as the provider names it</span>
          <Input value={model} onChange={(e) => setModel(e.target.value)} className="max-w-md" />
        </label>
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted-foreground">
            Key{preset && !preset.needs_key ? " (not needed for a local model)" : ""}
          </span>
          <Input
            type="password"
            autoComplete="off"
            value={key}
            onChange={(e) => setKey(e.target.value)}
            placeholder={cfg.has_key && cfg.provider === provider ? "saved; type to replace" : ""}
            className="max-w-md"
          />
        </label>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" size="sm" disabled={save.isPending || model.trim() === ""}>
            {save.isPending ? "Saving…" : "Save"}
          </Button>
          {cfg.has_key && cfg.provider === provider && (
            <Button
              type="button"
              size="sm"
              variant="ghost"
              disabled={save.isPending}
              onClick={() => save.mutate({ provider, baseUrl, model, apiKey: "" })}
            >
              Remove the key
            </Button>
          )}
        </div>
        {save.error && <p className="text-destructive">{save.error.message}</p>}
        {cfg.configured && <p className="text-muted-foreground text-xs">{privacyLine(cfg)}</p>}
      </form>
    </SectionCard>
  );
}
