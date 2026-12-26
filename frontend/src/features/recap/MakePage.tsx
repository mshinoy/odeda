// The recap for anyone, outside the app: their files are read in their browser, or their
// Strava list is fetched by it. Nothing about them is kept. The page is always dark, so the
// videos stand out, whatever the app's own theme is.
import "@fontsource/barlow-condensed/700-italic.css";
import "@fontsource/barlow-condensed/900-italic.css";
import { Lock } from "lucide-react";
import { useConfig } from "@/api/queries/useSettings";
import { useCallback, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { NativeSelect } from "@/components/NativeSelect";
import { Button } from "@/components/ui/button";
import { readFiles } from "@/features/recap/files/readFiles";
import { PLACE_STYLES, type RecapLook } from "@/features/recap/drawRecap";
import { KindPicker } from "@/features/recap/KindPicker";
import { LengthPicker } from "@/features/recap/LengthPicker";
import { usableLength } from "@/features/recap/lengths";
import { countKinds, usableKinds } from "@/features/recap/kinds";
import { usePlaces } from "@/features/recap/places/usePlaces";
import { PLACES_CREDIT } from "@/features/recap/places/places";
import { mapsNotice } from "@/features/recap/dialTiles";
import { InAppNotice } from "@/features/recap/InAppNotice";
import { MapsOptIn } from "@/features/recap/MapsOptIn";
import { HeroReel, RouteBackdrop, StylePicker } from "@/features/recap/MakeShowcase";
import { SIZES, THEMES } from "@/features/recap/options";
import { Player } from "@/features/recap/RecapPage";
import { SAMPLE_YEAR, sampleActivities } from "@/features/recap/sample";
import { buildRecap, defaultYear, RECAP_KINDS, type RecapKind } from "@/features/recap/recapModel";
import { StravaConnect } from "@/features/recap/StravaConnect";
import type { RecapActivity } from "@/api/adapters";
import { colorTokens, cssVariables, recapColors } from "@/design/tokens";
import contours from "@/welcome/contours.svg?url";
import { presetChoices, presetOf } from "@/lib/format";
import { useUnitsStore } from "@/store/units";

const PAGE_STYLE = {
  ...cssVariables(colorTokens.dark),
  // "Night sprint": deep teal-black, volt for what to press, pink for speed.
  "--background": "#071d24",
  "--foreground": "#f4fbe9",
  "--card": "#0c2831",
  "--card-foreground": "#f4fbe9",
  "--muted-foreground": "#9dc0c6",
  "--border": "#1f4b57",
  "--input": "#1f4b57",
  "--primary": "#c8f135",
  "--primary-foreground": "#071d24",
  "--secondary": "#12333d",
  "--secondary-foreground": "#f4fbe9",
  "--accent": "#12333d",
  "--accent-foreground": "#f4fbe9",
  "--popover": "#0c2831",
  "--popover-foreground": "#f4fbe9",
  "--ring": "#c8f135",
  "--make-pink": recapColors.dark.stripe,
  backgroundImage: `url("${contours}")`,
  backgroundSize: "800px 1200px",
  "--make-run": recapColors.dark.run,
  "--make-ride": recapColors.dark.ride,
  "--make-walk": recapColors.dark.walk,
  colorScheme: "dark",
} as CSSProperties;

export function MakePage() {
  const [look, setLook] = useState<RecapLook>({
    style: "months",
    size: "story",
    theme: "dark",
    maps: true,
  });
  const studio = useRef<HTMLElement>(null);
  const video = useRef<HTMLElement>(null);
  // Counts presses of "Make my video", so each one plays it from the start.
  const [made, setMade] = useState(0);
  const sampleYear = useMemo(() => sampleActivities(), []);
  const reel = useMemo(() => buildRecap(SAMPLE_YEAR, sampleYear), [sampleYear]);
  const [activities, setActivities] = useState<RecapActivity[] | null>(null);
  const [picked, setPicked] = useState<RecapKind[]>([...RECAP_KINDS]);
  const { places, problem: placesProblem } = usePlaces(PLACE_STYLES.includes(look.style));
  const [year, setYear] = useState<number | null>(null);
  const [progress, setProgress] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const units = useUnitsStore((state) => state.choices);
  const setUnits = useUnitsStore((state) => state.setChoices);

  const years = useMemo(
    () => [...new Set(activities?.map((a) => Number(a.day.slice(0, 4))))].sort((a, b) => b - a),
    [activities],
  );
  const chosen = year ?? defaultYear(years);
  const ofYear = useMemo(
    () =>
      activities && chosen ? activities.filter((a) => a.day.startsWith(String(chosen))) : null,
    [activities, chosen],
  );
  const counts = useMemo(() => countKinds(ofYear ?? sampleYear), [ofYear, sampleYear]);
  const kinds = useMemo(() => usableKinds(picked, counts), [picked, counts]);
  const sample = useMemo(
    () => buildRecap(SAMPLE_YEAR, sampleYear, { kinds, places }),
    [sampleYear, kinds, places],
  );
  const model = useMemo(
    () => (ofYear && chosen ? buildRecap(chosen, ofYear, { kinds, places }) : null),
    [ofYear, chosen, kinds, places],
  );

  const load = useCallback((found: RecapActivity[], empty: string) => {
    setYear(null);
    setActivities(found.length ? found : null);
    setProblem(found.length ? null : empty);
    if (found.length) studio.current?.scrollIntoView({ behavior: "smooth" });
  }, []);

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

  const shown = model ?? sample;
  const played = useMemo(() => ({ ...look, length: usableLength(shown, look) }), [shown, look]);
  // The public demo has a front page and a demo to send people to; an install of one's own
  // has neither, only the app behind "/".
  const demo = useConfig().data?.demo;
  const away = activities ? "_blank" : undefined;
  const found = `${activities?.length ?? 0} ${activities?.length === 1 ? "activity" : "activities"} read`;
  return (
    <div
      className="dark bg-background text-foreground min-h-svh overflow-x-clip"
      style={PAGE_STYLE}
    >
      <InAppNotice />
      <header className="relative isolate">
        <RouteBackdrop />
        {/* On a phone: headline, the video moving, what to do now. Side by side when wide. */}
        <div className="mx-auto grid max-w-5xl items-center gap-x-10 gap-y-5 px-6 py-6 md:grid-cols-[1.2fr_1fr] md:py-12">
          <div className="flex flex-col gap-3 md:self-end">
            <p className="display flex items-center gap-2 text-xl text-[var(--make-run)]">
              {/* Another tab once there are activities: leaving would lose them. */}
              <a href="/" target={away} className="flex items-center gap-2 hover:underline">
                <img src="/favicon-mark.svg" width="36" height="32" alt="" />
                Odeda wrapped
              </a>
              <span lang="ml" className="malayalam ml-2 text-[var(--make-pink)]">
                ഓടെടാ
              </span>
            </p>
            <h1 className="display text-5xl leading-[0.9] sm:text-8xl">
              Your year,
              <br />
              drawn in <span className="text-[var(--make-run)]">lines</span>.
            </h1>
            <span aria-hidden className="speed-stripe" />
          </div>
          <div className="flex justify-center md:col-start-2 md:row-span-2 md:row-start-1">
            <HeroReel model={reel} />
          </div>
          <div className="flex flex-col items-center gap-4 md:items-start md:self-start">
            <div className="flex flex-wrap justify-center gap-3">
              <a
                href="#add"
                className="display rounded-full bg-[var(--make-run)] px-5 py-2.5 text-xl text-black transition hover:scale-105"
              >
                Make yours ↓
              </a>
              <a href="#export" className="display rounded-full border-2 px-4 py-2 text-xl">
                No export yet?
              </a>
            </div>
            <p className="text-muted-foreground max-w-md text-center text-lg md:text-left">
              Every run, ride and walk of your year in a short video, from your Strava or Garmin
              export or your FIT, GPX and TCX files.
            </p>
            <ul className="flex flex-wrap justify-center gap-2 text-sm md:justify-start">
              {["Free", "No account", "Nothing uploaded", "Runs, rides, walks"].map((text) => (
                <li key={text} className="bg-card rounded-full border px-3 py-1">
                  {text}
                </li>
              ))}
            </ul>
          </div>
        </div>
      </header>

      <main className="mx-auto flex max-w-5xl flex-col gap-20 px-6 py-16">
        <Step number="01" title="Add your activities" id="add">
          <section
            className="bg-card flex w-full flex-col items-center gap-3 rounded-2xl border-2 border-dashed p-10 text-center transition hover:border-[var(--make-run)]"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              void take([...e.dataTransfer.files]);
            }}
          >
            <p className="display text-3xl">Drop your Strava or Garmin export here</p>
            <p className="text-muted-foreground max-w-md text-sm">
              The export ZIP, or FIT, GPX and TCX files.
            </p>
            <Button asChild size="lg">
              <label className="cursor-pointer">
                Choose files
                <input
                  type="file"
                  multiple
                  // No `accept`: phones grey out .fit and .tcx files they do not know.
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
          <PrivacyNote />
          {activities && (
            <p role="status" className="display text-2xl text-[var(--make-walk)]">
              ✓ {found}
            </p>
          )}
          <StravaConnect onActivities={load} />
          {problem && (
            <p role="alert" className="text-destructive text-sm">
              {problem}
            </p>
          )}
          <div id="export" className="flex w-full scroll-mt-6 flex-col items-center gap-3">
            <h3 className="display text-2xl">No export yet? Ask today, come back when it lands</h3>
          </div>
          <div className="grid w-full gap-3 sm:grid-cols-3">
            <HowTo from="Strava" kind="run">
              On strava.com, not the app: Settings, My Account, Download or Delete Your Account,
              Request Your Archive. It arrives by email.{" "}
              <ExportLink href="https://support.strava.com/hc/en-us/articles/216918437">
                How to
              </ExportLink>
            </HowTo>
            <HowTo from="Garmin" kind="ride">
              Account Management Centre, Export Your Data. It arrives by email, which can take a few
              days.{" "}
              <ExportLink href="https://www.garmin.com/account/datamanagement/">
                Ask Garmin
              </ExportLink>
            </HowTo>
            <HowTo from="Just a few files" kind="walk">
              Any watch or app that saves FIT, GPX or TCX. Choose several at once.
            </HowTo>
          </div>
        </Step>

        <Step number="02" title="Pick your look" ref={studio}>
          <div className="flex w-full flex-wrap items-center justify-center gap-3">
            <Segmented
              label="Size"
              options={SIZES}
              value={look.size}
              onPick={(size) => setLook({ ...look, size })}
            />
            <Segmented
              label="Video theme"
              options={THEMES}
              value={look.theme}
              onPick={(theme) => setLook({ ...look, theme })}
            />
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
            {model && (
              <NativeSelect
                aria-label="Year"
                value={model.year}
                onChange={(e) => setYear(Number(e.target.value))}
              >
                {years.map((y) => (
                  <option key={y} value={y}>
                    {y}
                  </option>
                ))}
              </NativeSelect>
            )}
          </div>
          <KindPicker
            counts={counts}
            value={kinds}
            onChange={setPicked}
            className="flex-wrap justify-center"
          />
          <LengthPicker
            model={shown}
            look={look}
            onPick={(length) => setLook({ ...look, length })}
          />
          <StylePicker
            key={JSON.stringify(units)}
            model={shown}
            look={look}
            onPick={(style) => setLook({ ...look, style })}
          />
          {look.style === "dial" && (
            <MapsOptIn on={look.maps ?? false} onChange={(maps) => setLook({ ...look, maps })} />
          )}
          {placesProblem && PLACE_STYLES.includes(look.style) && (
            <p role="alert" className="text-destructive text-sm">
              {placesProblem}. The video works without city names; reload to try again.
            </p>
          )}
          {model && (
            <div className="flex flex-col items-center gap-2">
              <button
                type="button"
                className="display rounded-full bg-[var(--make-run)] px-10 py-4 text-3xl text-black transition hover:scale-105"
                onClick={() => {
                  setMade(made + 1);
                  video.current?.scrollIntoView({ behavior: "smooth" });
                }}
              >
                Make my video ↓
              </button>
              <p className="text-muted-foreground text-sm">{found}. Pick a style above first.</p>
            </div>
          )}
        </Step>

        {model && (
          <Step number="03" title="Your video" ref={video}>
            <div className="flex w-full flex-col items-center gap-4">
              <Player
                key={`${made} ${model.year} ${look.style} ${look.size} ${look.theme} ${kinds.join(" ")} ${look.maps} ${played.length}`}
                model={model}
                look={played}
                note="Your video is made in your browser. Your files are never uploaded."
              />
              {demo && (
                <p className="text-muted-foreground mt-6 max-w-md border-t pt-6 text-center">
                  Training for a race? Odeda tells you if you're on track.{" "}
                  <a
                    className="text-[var(--make-run)] underline underline-offset-2"
                    href="/status"
                    target="_blank"
                  >
                    Try the demo →
                  </a>
                </p>
              )}
            </div>
          </Step>
        )}
      </main>

      <footer className="text-muted-foreground mx-auto flex max-w-5xl justify-center gap-6 border-t px-6 py-6 text-sm">
        {demo && (
          <a className="hover:underline" href="/status" target={away}>
            Demo
          </a>
        )}
        <a className="hover:underline" href="https://github.com/mshinoy/odeda" target={away}>
          GitHub
        </a>
        <a
          className="hover:underline"
          href="#privacy"
          onClick={() => document.getElementById("privacy")?.setAttribute("open", "")}
        >
          Privacy
        </a>
      </footer>
    </div>
  );
}

/** One line under the upload box; the rest opens in place for those who want it. */
function PrivacyNote() {
  return (
    <details
      id="privacy"
      className="text-muted-foreground -mt-3 w-full scroll-mt-6 text-center text-xs"
    >
      <summary className="cursor-pointer list-none [&::-webkit-details-marker]:hidden">
        <Lock aria-hidden className="mr-1 inline size-3 align-[-1px]" />
        Made in your browser. Your files are never uploaded.{" "}
        <span className="text-foreground underline underline-offset-2">Privacy</span>
      </summary>
      <ul className="mx-auto mt-3 flex max-w-xl list-disc flex-col gap-1.5 pl-5 text-left">
        <li>
          No account, no sign-up. Close the tab and your activities are gone. Only your choice of
          kilometres or miles is remembered, in your browser.
        </li>
        <li>
          The Timeline and Dial styles name the city each activity started in. They look your starts
          up in a list of cities that comes with this page, in your browser, so no route, start or
          place is sent anywhere to find it. {PLACES_CREDIT}
        </li>
        <li>Dial shows real maps unless you turn them off. {mapsNotice()}</li>
        <li>
          odeda.run keeps a basic visit log for about 90 days: IP address, country, page, browser
          and the site you came from. Map requests are left out of it. It is served through
          Cloudflare.
        </li>
        <li>
          The code is open source:{" "}
          <a className="underline" href="https://github.com/mshinoy/odeda">
            read it on GitHub
          </a>
          , or{" "}
          <a className="underline" href="https://github.com/mshinoy/odeda/issues">
            ask a question
          </a>
          .
        </li>
      </ul>
    </details>
  );
}

function Step({
  number,
  title,
  id,
  ref,
  children,
}: {
  number: string;
  title: string;
  id?: string;
  ref?: React.Ref<HTMLElement>;
  children: ReactNode;
}) {
  return (
    <section id={id} ref={ref} className="flex scroll-mt-6 flex-col items-center gap-6">
      <h2 className="display flex w-full items-baseline gap-3 border-b pb-2 text-4xl sm:text-5xl">
        <span className="text-[var(--make-run)]">{number}</span>
        {title}
      </h2>
      {children}
    </section>
  );
}

function ExportLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a className="text-foreground underline" href={href} target="_blank" rel="noreferrer">
      {children}
    </a>
  );
}

function HowTo({ from, kind, children }: { from: string; kind: string; children: ReactNode }) {
  return (
    <div
      className="bg-card rounded-xl border border-t-4 p-4"
      style={{ borderTopColor: `var(--make-${kind})` }}
    >
      <h3 className="display text-2xl">{from}</h3>
      <p className="text-muted-foreground mt-1 text-sm">{children}</p>
    </div>
  );
}

function Segmented<T extends string>({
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
    <div role="radiogroup" aria-label={label} className="flex overflow-hidden rounded-lg border-2">
      {options.map(([key, text]) => (
        <button
          key={key}
          type="button"
          role="radio"
          aria-checked={value === key}
          onClick={() => onPick(key)}
          className="display aria-checked:bg-foreground aria-checked:text-background px-4 py-1.5 text-lg"
        >
          {text}
        </button>
      ))}
    </div>
  );
}
