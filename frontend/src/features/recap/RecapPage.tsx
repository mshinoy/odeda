import "@fontsource/barlow-condensed/600-italic.css";
import "@fontsource/barlow-condensed/700-italic.css";
import "@fontsource/barlow-condensed/900-italic.css";
import { Download, RotateCcw, Share2 } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useRecap } from "@/api/queries/useRecap";
import { NativeSelect } from "@/components/NativeSelect";
import { Button } from "@/components/ui/button";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { canEncodeVideo } from "@/features/activity/export/runExport";
import { drawRecap, RECAP_FACES, RECAP_SIZES, type RecapLook } from "@/features/recap/drawRecap";
import { exportRecap } from "@/features/recap/exportRecap";
import { SIZES, STYLES, THEMES } from "@/features/recap/options";
import { buildRecap, DURATION_S, type RecapModel } from "@/features/recap/recapModel";
import { useUnitsStore } from "@/store/units";

function save(file: File) {
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = file.name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export function RecapPage() {
  const [year, setYear] = useState<number | null>(null);
  const query = useRecap(year);
  const data = query.data;
  const model = useMemo(() => (data?.year ? buildRecap(data.year, data.activities) : null), [data]);

  if (query.error) return <p role="alert">Could not load the recap: {query.error.message}</p>;
  if (!data) return <p className="text-muted-foreground text-sm">Loading your year…</p>;
  if (!model) return <p className="text-muted-foreground text-sm">No activities to recap yet.</p>;
  return (
    <RecapStudio
      model={model}
      years={data.years}
      onYear={setYear}
      note="The video is made in your browser. Private activities are left out."
    />
  );
}

/** The choices, the player and the download, for a year from wherever it came. */
export function RecapStudio({
  model,
  years,
  onYear,
  note,
}: {
  model: RecapModel;
  years: number[];
  onYear: (year: number) => void;
  note: string;
}) {
  const [look, setLook] = useState<RecapLook>({ style: "months", size: "story", theme: "dark" });
  return (
    <div className="flex flex-col items-center gap-4">
      <div className="flex flex-wrap items-center justify-center gap-3">
        <NativeSelect
          aria-label="Year"
          value={model.year}
          onChange={(e) => onYear(Number(e.target.value))}
        >
          {years.map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </NativeSelect>
        <Choice
          label="Style"
          options={STYLES}
          value={look.style}
          onPick={(style) => setLook({ ...look, style })}
        />
        <Choice
          label="Size"
          options={SIZES}
          value={look.size}
          onPick={(size) => setLook({ ...look, size })}
        />
        <Choice
          label="Video theme"
          options={THEMES}
          value={look.theme}
          onPick={(theme) => setLook({ ...look, theme })}
        />
      </div>
      {/* A new year or look is a new player: it starts again and drops any export. */}
      <Player
        key={`${model.year} ${look.style} ${look.size} ${look.theme}`}
        model={model}
        look={look}
        note={note}
      />
    </div>
  );
}

function Choice<T extends string>({
  label,
  options,
  value,
  onPick,
}: {
  label: string;
  options: [T, string][];
  value: T;
  onPick: (value: T) => void;
}) {
  return (
    <ToggleGroup
      type="single"
      variant="outline"
      size="sm"
      spacing={0}
      aria-label={label}
      value={value}
      // Radix sends "" when the chosen one is pressed again; keep what was chosen.
      onValueChange={(next) => next && onPick(next as T)}
    >
      {options.map(([key, text]) => (
        <ToggleGroupItem key={key} value={key}>
          {text}
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}

export function Player({
  model,
  look,
  note,
}: {
  model: RecapModel;
  look: RecapLook;
  note: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const abort = useRef<AbortController | null>(null);
  const [run, setRun] = useState(0);
  const [share, setShare] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const units = useUnitsStore((state) => state.choices);
  const size = RECAP_SIZES[look.size];
  const exporting = share !== null;

  useEffect(() => () => abort.current?.abort(), []);

  useEffect(() => {
    const ctx = canvasRef.current?.getContext("2d");
    // The preview rests while the video is being made, to leave it the machine.
    if (!ctx || exporting) return;
    let frame = 0;
    let started: number | null = null;
    let cancelled = false;
    const tick = (now: number) => {
      started ??= now;
      const t = Math.min(DURATION_S, (now - started) / 1000);
      drawRecap(ctx, model, look, t);
      if (t < DURATION_S) frame = requestAnimationFrame(tick);
    };
    void Promise.all(RECAP_FACES.map((face) => document.fonts.load(face))).finally(() => {
      if (!cancelled) frame = requestAnimationFrame(tick);
    });
    return () => {
      cancelled = true;
      cancelAnimationFrame(frame);
    };
  }, [model, look, run, units, exporting]);

  // Sharing has to come straight from a tap, and making the file takes longer than a tap
  // lasts: so the finished file waits here for its own button. Forgotten with the look.
  const [made, setMade] = useState<{ file: File; model: RecapModel; look: RecapLook } | null>(null);
  const file = made && made.model === model && made.look === look ? made.file : null;

  const shareVideo = async (video: File) => {
    try {
      await navigator.share({ files: [video] });
    } catch (cause) {
      if (cause instanceof Error && cause.name !== "AbortError")
        setError("Sharing did not work here. Save the video instead.");
    }
  };

  const download = async () => {
    const controller = new AbortController();
    abort.current = controller;
    setError(null);
    setShare(0);
    try {
      const blob = await exportRecap(model, look, setShare, controller.signal);
      const video = new File([blob], `odeda-${model.year}-${look.style}-${look.size}.mp4`, {
        type: "video/mp4",
      });
      if (navigator.canShare?.({ files: [video] })) setMade({ file: video, model, look });
      else save(video);
    } catch (cause) {
      if (!controller.signal.aborted)
        setError(cause instanceof Error ? cause.message : "The video could not be made");
    } finally {
      setShare(null);
    }
  };

  return (
    <>
      <canvas
        ref={canvasRef}
        width={size.width}
        height={size.height}
        role="img"
        aria-label={`Animation of the routes of ${model.year}`}
        className="h-auto max-h-[min(72svh,900px)] w-auto max-w-full rounded-lg border"
        style={{ aspectRatio: `${size.width} / ${size.height}` }}
      />
      <div className="flex items-center gap-2">
        <Button variant="outline" size="sm" disabled={exporting} onClick={() => setRun(run + 1)}>
          <RotateCcw /> Replay
        </Button>
        {exporting ? (
          <Button variant="outline" size="sm" onClick={() => abort.current?.abort()}>
            Cancel ({Math.round((share ?? 0) * 100)}%)
          </Button>
        ) : (
          <>
            {file ? (
              <>
                <Button size="sm" onClick={() => void shareVideo(file)}>
                  <Share2 /> Share video
                </Button>
                <Button variant="outline" size="sm" onClick={() => save(file)}>
                  <Download /> Save
                </Button>
              </>
            ) : (
              <Button size="sm" disabled={!canEncodeVideo()} onClick={() => void download()}>
                <Download /> Download video
              </Button>
            )}
          </>
        )}
      </div>
      {!canEncodeVideo() && (
        <p className="text-muted-foreground text-xs">
          This browser cannot make a video. Open this page in Safari or Chrome (over HTTPS).
        </p>
      )}
      {error && (
        <p role="alert" className="text-destructive text-sm">
          {error}
        </p>
      )}
      <p className="text-muted-foreground max-w-xl text-center text-xs">
        15 seconds, no sound. Route shapes only, with no map or place names. {note}
      </p>
    </>
  );
}
