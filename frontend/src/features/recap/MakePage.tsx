// The recap for anyone, outside the app: their files are read in their browser, or their
// Strava list is fetched by it. Nothing about them is kept.
import { useMemo, useState } from "react";
import { NativeSelect } from "@/components/NativeSelect";
import { Button } from "@/components/ui/button";
import { readFiles } from "@/features/recap/files/readFiles";
import { RecapStudio } from "@/features/recap/RecapPage";
import { buildRecap } from "@/features/recap/recapModel";
import { StravaConnect } from "@/features/recap/StravaConnect";
import type { RecapActivity } from "@/api/adapters";
import { presetChoices, presetOf } from "@/lib/format";
import { useUnitsStore } from "@/store/units";

export function MakePage() {
  const [activities, setActivities] = useState<RecapActivity[] | null>(null);
  const [year, setYear] = useState<number | null>(null);
  const [progress, setProgress] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const units = useUnitsStore((state) => state.choices);
  const setUnits = useUnitsStore((state) => state.setChoices);

  const years = useMemo(
    () => [...new Set(activities?.map((a) => Number(a.day.slice(0, 4))))].sort((a, b) => b - a),
    [activities],
  );
  const chosen = year ?? years[0];
  const model = useMemo(
    () =>
      activities && chosen
        ? buildRecap(
            chosen,
            activities.filter((a) => a.day.startsWith(String(chosen))),
          )
        : null,
    [activities, chosen],
  );

  const load = (found: RecapActivity[], empty: string) => {
    setYear(null);
    setActivities(found.length ? found : null);
    setProblem(found.length ? null : empty);
  };

  const take = async (files: File[]) => {
    if (files.length === 0) return;
    setProblem(null);
    setProgress("Opening your files…");
    try {
      const result = await readFiles(files, (done, total) =>
        setProgress(`Read ${done} of ${total}`),
      );
      load(result.activities, "No runs, rides or walks were found in those files.");
    } catch (cause) {
      setProblem(cause instanceof Error ? cause.message : "Those files could not be read");
    } finally {
      setProgress(null);
    }
  };

  return (
    <main className="mx-auto flex max-w-3xl flex-col items-center gap-6 px-6 py-10">
      <header className="text-center">
        <h1 className="text-3xl font-semibold">Your year in lines</h1>
        <p className="text-muted-foreground mt-2 text-sm">
          A 15-second video of your runs, rides and walks. Nothing about you is stored.
        </p>
      </header>

      <NativeSelect
        aria-label="Units"
        value={presetOf(units) ?? "metric"}
        onChange={(e) =>
          setUnits(presetChoices(e.target.value === "imperial" ? "imperial" : "metric"))
        }
      >
        <option value="metric">Kilometres</option>
        <option value="imperial">Miles</option>
      </NativeSelect>

      <section
        className="border-input flex w-full flex-col items-center gap-3 rounded-xl border border-dashed p-8 text-center"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          void take([...e.dataTransfer.files]);
        }}
      >
        <p className="font-medium">Drop your Strava or Garmin export here</p>
        <p className="text-muted-foreground text-xs">
          The export ZIP, or FIT, GPX and TCX files. They are read on this device and never
          uploaded.
        </p>
        <Button asChild variant="outline" size="sm">
          <label className="cursor-pointer">
            Choose files
            <input
              type="file"
              multiple
              accept=".zip,.fit,.gpx,.tcx,.gz"
              className="sr-only"
              onChange={(e) => {
                void take([...(e.target.files ?? [])]);
                e.target.value = "";
              }}
            />
          </label>
        </Button>
        {progress && (
          <p role="status" className="text-sm">
            {progress}
          </p>
        )}
      </section>

      <StravaConnect onActivities={load} />

      {problem && (
        <p role="alert" className="text-destructive text-sm">
          {problem}
        </p>
      )}
      {model && (
        <RecapStudio
          model={model}
          years={years}
          onYear={setYear}
          note="your data stays on this device"
        />
      )}

      <footer className="text-muted-foreground max-w-xl space-y-2 text-xs">
        <p>
          <strong>Getting your export.</strong> Strava: Settings, My Account, Download or Delete
          Your Account, Request Your Archive. Garmin: Account Management Centre, Export Your Data.
          Both arrive by email, which can take a while.
        </p>
        <p>
          <strong>Privacy.</strong> Files never leave your browser. There are no accounts, cookies
          or saved data here. Questions:{" "}
          <a className="underline" href="https://github.com/mshinoy/odeda/issues">
            github.com/mshinoy/odeda
          </a>
          .
        </p>
      </footer>
    </main>
  );
}
