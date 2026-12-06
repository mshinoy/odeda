import { Upload } from "lucide-react";
import { useRef } from "react";
import {
  useGarminExportStatus,
  useGarminExportUpload,
  useRefreshAfterImport,
} from "@/api/queries/useGarminExport";
import { SectionCard } from "@/components/SectionCard";
import { Button } from "@/components/ui/button";
import {
  finishedSentence,
  readingPercent,
} from "@/features/settings/garminExportSummary";

/**
 * The way in that needs no Garmin sign-in: Garmin's own "Export Your Data" ZIP, uploaded
 * here. It is the first thing a new person can do, and it keeps working if the unofficial
 * Garmin login ever stops.
 */
export function GarminExportPanel() {
  const status = useGarminExportStatus();
  const { upload, uploading, fraction, error } = useGarminExportUpload();
  useRefreshAfterImport(status.data?.state);
  const input = useRef<HTMLInputElement>(null);

  const reading = status.data?.state === "running";
  const busy = uploading || reading;
  const sentence = status.data ? finishedSentence(status.data) : null;

  return (
    <SectionCard title="Import your Garmin export" question="Start with your history, no sign-in.">
      <div className="flex w-full flex-col gap-3 text-sm">
        <p className="text-muted-foreground">
          In Garmin Connect, open Account, then Data Management, then Export Your Data, and ask for
          the export. Garmin emails a ZIP in a few days; upload it here as it is, without opening it.
          Nothing is sent anywhere else, and loading the same export twice is safe.
        </p>

        <input
          ref={input}
          type="file"
          accept=".zip,application/zip"
          className="sr-only"
          aria-label="Garmin export ZIP"
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = "";
            if (file) void upload(file);
          }}
        />
        <div>
          <Button type="button" variant="outline" className="gap-2" disabled={busy} onClick={() => input.current?.click()}>
            <Upload className="size-4" />
            {uploading ? "Uploading…" : reading ? "Reading…" : "Choose the ZIP"}
          </Button>
        </div>

        {uploading && fraction !== null && (
          <p role="status" className="text-muted-foreground">
            Uploading {Math.round(fraction * 100)}%. Keep this page open.
          </p>
        )}
        {reading && status.data && (
          <p role="status" className="text-muted-foreground">
            Reading the export, {readingPercent(status.data)}% ({status.data.done} of {status.data.total} files).
            You can leave this page; it carries on.
          </p>
        )}
        {error && <p className="text-delta-bad">{error}</p>}
        {!busy && sentence && (
          <p role="status" className={status.data?.state === "error" ? "text-delta-bad" : "text-muted-foreground"}>
            {sentence}
          </p>
        )}
      </div>
    </SectionCard>
  );
}
