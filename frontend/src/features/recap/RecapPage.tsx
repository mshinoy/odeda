import "@fontsource/anek-malayalam/800.css";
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
import type { RecapActivity } from "@/api/adapters";
import {
  drawRecap,
  loadRecapFonts,
  PLACE_STYLES,
  RECAP_SIZES,
  recapDuration,
  type RecapLook,
} from "@/features/recap/drawRecap";
import { loadTiles } from "@/features/recap/dialTiles";
import { exportRecap } from "@/features/recap/exportRecap";
import { MapsOptIn } from "@/features/recap/MapsOptIn";
import { SIZES, STYLES, THEMES } from "@/features/recap/options";
import { KindPicker } from "@/features/recap/KindPicker";
import { LengthPicker } from "@/features/recap/LengthPicker";
import { usableLength } from "@/features/recap/lengths";
import { countKinds, usableKinds } from "@/features/recap/kinds";
import { usePlaces } from "@/features/recap/places/usePlaces";
import { PLACES_CREDIT } from "@/features/recap/places/places";
import {
  buildRecap,
  RECAP_KINDS,
  type RecapKind,
  type RecapModel,
} from "@/features/recap/recapModel";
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

  if (query.error) return <p role="alert">Could not load the recap: {query.error.message}</p>;
  if (!data) return <p className="text-muted-foreground text-sm">Loading your year…</p>;
  if (!data.year)
    return <p className="text-muted-foreground text-sm">No activities to recap yet.</p>;
  return (
    <RecapStudio
      year={data.year}
      activities={data.activities}
      years={data.years}
      onYear={setYear}
      note="The video is made in your browser. Private activities are left out."
    />
  );
}

/** The choices, the player and the download, for a year from wherever it came. */
export function RecapStudio({
  year,
  activities,
  years,
  onYear,
  note,
}: {
  year: number;
  activities: RecapActivity[];
  years: number[];
  onYear: (year: number) => void;
  note: string;
}) {
  const [look, setLook] = useState<RecapLook>({
    style: "months",
    size: "story",
    theme: "dark",
    maps: true,
  });
  const [picked, setPicked] = useState<RecapKind[]>([...RECAP_KINDS]);
  const counts = useMemo(() => countKinds(activities), [activities]);
  const kinds = useMemo(() => usableKinds(picked, counts), [picked, counts]);
  const { places } = usePlaces(PLACE_STYLES.includes(look.style));
  const model = useMemo(
    () => buildRecap(year, activities, { kinds, places }),
    [year, activities, kinds, places],
  );
  const played = useMemo(() => ({ ...look, length: usableLength(model, look) }), [model, look]);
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
      <KindPicker counts={counts} value={kinds} onChange={setPicked} />
      <LengthPicker model={model} look={look} onPick={(length) => setLook({ ...look, length })} />
      {look.style === "dial" && (
        <MapsOptIn on={look.maps ?? false} onChange={(maps) => setLook({ ...look, maps })} />
      )}
      {/* A new year or look is a new player: it starts again and drops any export. */}
      <Player
        key={`${model.year} ${look.style} ${look.size} ${look.theme} ${kinds.join(" ")} ${look.maps} ${played.length}`}
        model={model}
        look={played}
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
  const withMaps = look.maps === true && look.style === "dial";
  const [mapsReady, setMapsReady] = useState<RecapModel | null>(null);
  const units = useUnitsStore((state) => state.choices);
  const size = RECAP_SIZES[look.size];
  const duration = recapDuration(model, look);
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
      const t = Math.min(duration, (now - started) / 1000);
      drawRecap(ctx, model, look, t);
      if (t < duration) frame = requestAnimationFrame(tick);
    };
    // Every map is fetched and decoded before the first frame moves, so none pops in late.
    void Promise.all([loadRecapFonts(), withMaps ? loadTiles(model, look.theme) : null]).finally(
      () => {
        if (cancelled) return;
        setMapsReady(model);
        frame = requestAnimationFrame(tick);
      },
    );
    return () => {
      cancelled = true;
      cancelAnimationFrame(frame);
    };
  }, [model, look, run, units, exporting, duration, withMaps]);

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
      const sports = model.kinds.length < RECAP_KINDS.length ? `-${model.kinds.join("-")}` : "";
      const seconds = look.length && look.length !== "auto" ? `-${look.length}s` : "";
      const name = `odeda-${model.year}-${look.style}${sports}${seconds}-${look.size}.mp4`;
      const video = new File([blob], name, {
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
      {withMaps && mapsReady !== model && (
        <p role="status" className="text-muted-foreground text-xs">
          Loading maps…
        </p>
      )}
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
        {duration} seconds, no sound.{" "}
        {PLACE_STYLES.includes(look.style)
          ? `City names, worked out in your browser${look.maps && look.style === "dial" ? ", on Mapbox maps" : ", and no map"}. ${PLACES_CREDIT}`
          : "Route shapes only, with no map or place names."}{" "}
        {note}
      </p>
    </>
  );
}
