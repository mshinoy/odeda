import type { RunningForm } from "@/api/adapters";
import { cn } from "@/lib/utils";
import { economyLine, fadeLines, formTiles, powerZoneShares } from "@/features/activity/runningForm";

// Zone 1 is the easiest; the ramp deepens with the zone, in the page's own accent.
const ZONE_OPACITY = [0.3, 0.45, 0.6, 0.8, 1];

/**
 * Power and running form for the run, from a watch that records them. Only the measures
 * the watch recorded are shown, so a run from a watch that does not has no panel at all.
 */
export function RunningFormPanel({ form }: { form: RunningForm }) {
  const tiles = formTiles(form);
  const zones = powerZoneShares(form.powerZoneS);
  const fade = fadeLines(form.formFade);
  const economy = economyLine(form);
  return (
    <section className="bg-card shadow-card flex flex-col gap-4 rounded-2xl border p-5">
      <h2 className="text-lg font-semibold">Power and form</h2>
      <dl className="grid grid-cols-2 gap-x-8 gap-y-5 sm:grid-cols-4 lg:grid-cols-7">
        {tiles.map((t) => (
          <div key={t.key} className="flex flex-col gap-0.5">
            <dt className="text-muted-foreground text-xs">{t.label}</dt>
            <dd className="text-xl font-semibold tabular-nums">{t.value}</dd>
            {t.note && <dd className="text-muted-foreground text-xs">{t.note}</dd>}
          </div>
        ))}
      </dl>
      {economy && <p className="text-sm">{economy}</p>}
      {fade.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <h3 className="text-muted-foreground text-xs">
            Through the run: first half of the running against the second
          </h3>
          <ul className="flex flex-wrap gap-x-8 gap-y-1 text-sm">
            {fade.map((f) => (
              <li key={f.key} className="flex items-baseline gap-2">
                <span className="text-muted-foreground">{f.label}</span>
                <span className="tabular-nums">
                  {f.value}{" "}
                  <span
                    className={cn(
                      "text-xs font-medium",
                      f.tone === "worse" && "text-status-warning",
                      f.tone === "better" && "text-status-good",
                      f.tone === "steady" && "text-muted-foreground",
                    )}
                  >
                    {f.change}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {zones && (
        <div className="flex flex-col gap-1.5">
          <h3 className="text-muted-foreground text-xs">Time in power zones</h3>
          <div
            className="flex h-3 w-full overflow-hidden rounded-full"
            role="img"
            aria-label={zones.map((z) => `Zone ${z.zone} ${z.label}`).join(", ")}
          >
            {zones.map((z) =>
              z.pct > 0 ? (
                <div
                  key={z.zone}
                  className="bg-primary"
                  style={{ width: `${z.pct}%`, opacity: ZONE_OPACITY[z.zone - 1] }}
                  title={`Zone ${z.zone}: ${z.label}`}
                />
              ) : null,
            )}
          </div>
          <ul className="text-muted-foreground flex flex-wrap gap-x-4 text-xs tabular-nums">
            {zones.map((z) => (
              <li key={z.zone}>
                Z{z.zone} {z.seconds > 0 ? z.label : "–"}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
