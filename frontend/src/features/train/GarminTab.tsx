import { useGarminScores } from "@/api/queries/useGarminScores";
import { EmptyState } from "@/components/EmptyState";
import { Skeleton } from "@/components/ui/skeleton";
import {
  balanceRows,
  batteryLines,
  factors,
  humanize,
  raceRows,
  readings,
  recovery,
  sleepNeed,
} from "@/features/train/garminView";
import { formatDate, formatDuration, formatHeartRate } from "@/lib/format";
import { formatBand, setupChanges, setupSummary, toZoneSetup, zoneBands } from "@/lib/hrZones";
import { hrZoneColor } from "@/design/scales";
import { useTokens } from "@/design/theme";
import { cn } from "@/lib/utils";

const card = "bg-card shadow-card flex flex-col gap-3 rounded-2xl border p-5";

/**
 * Garmin's own numbers beside Odeda's: its race predictions against your actual efforts,
 * its readiness against ours, its load balance against its targets, and the scores the
 * Fenix 8 added. Where the two disagree the page says so and leaves it there: neither is
 * the right one.
 */
export function GarminTab() {
  const q = useGarminScores();
  const tokens = useTokens();
  if (q.isPending) return <Skeleton className="h-96 w-full rounded-2xl" />;
  if (q.error) return <EmptyState message={q.error.message} />;
  const v = q.data;
  if (!v.has_data) {
    return (
      <EmptyState message="No Garmin scores yet. They are fetched by the Scores step of a sync: press Sync in Settings." />
    );
  }
  const races = raceRows(v, (d) => formatDate(d));
  const balance = balanceRows(v.load_balance);
  const reads = readings(v);
  const fac = factors(v.readiness);
  const level = humanize(v.readiness?.readiness_level);
  const feedback = humanize(v.readiness?.readiness_feedback);
  const rec = recovery(
    typeof v.readiness?.recovery_time_min === "number" ? v.readiness.recovery_time_min : null,
  );
  const proj = v.odeda_projection;
  const sleep = sleepNeed(v.sleep);
  const battery = batteryLines(v.battery);
  const zones = toZoneSetup(v.hr_zones?.current);
  const changes = setupChanges(v.hr_zones?.history ?? []);

  return (
    <div className="flex flex-col gap-6">
      <section className={card}>
        <h2 className="text-lg font-semibold">Race predictions</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-muted-foreground text-left text-xs">
              <tr>
                <th className="py-1 pr-4 font-normal">Distance</th>
                <th className="py-1 pr-4 font-normal">Garmin predicts</th>
                <th className="py-1 pr-4 font-normal">Your best, last 12 months</th>
                <th className="py-1 font-normal">Since Garmin&apos;s first</th>
              </tr>
            </thead>
            <tbody>
              {races.map((r) => (
                <tr key={r.label} className="border-t">
                  <td className="py-2 pr-4">{r.label}</td>
                  <td className="py-2 pr-4 font-medium tabular-nums">{r.garmin}</td>
                  <td className="py-2 pr-4 tabular-nums">
                    {r.yourBest ?? <span className="text-muted-foreground">no effort</span>}
                    {r.gap && <div className="text-muted-foreground text-xs">{r.gap}</div>}
                  </td>
                  <td className="text-muted-foreground py-2 text-xs">{r.moved ?? "unchanged"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="text-muted-foreground text-xs">
          Garmin predicts from its VO2max estimate, not from your efforts, so it can be far faster
          than anything you have run.
          {proj && (
            <>
              {" "}
              Odeda projects {formatDuration(proj.seconds)} for your race from your{" "}
              {proj.from_label} best on {formatDate(proj.from_day)}, which is from real efforts.
            </>
          )}
        </p>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className={card}>
          <h2 className="text-lg font-semibold">Readiness</h2>
          <div className="grid grid-cols-2 gap-6">
            <div>
              <div className="text-muted-foreground text-xs">Garmin</div>
              <div className="text-lg font-semibold">{level ?? "no reading"}</div>
              {feedback && <div className="text-muted-foreground text-xs">{feedback}</div>}
              {rec && <div className="text-muted-foreground text-xs">Recovery time {rec}</div>}
            </div>
            <div>
              <div className="text-muted-foreground text-xs">Odeda</div>
              <div className="text-lg font-semibold tabular-nums">
                {v.odeda_readiness?.score === null || v.odeda_readiness?.score === undefined
                  ? "no score"
                  : Math.round(v.odeda_readiness.score)}
              </div>
              {v.odeda_readiness?.band && (
                <div className="text-muted-foreground text-xs">
                  {humanize(v.odeda_readiness.band)}
                </div>
              )}
            </div>
          </div>
          {fac.length > 0 && (
            <ul className="text-muted-foreground flex flex-wrap gap-x-4 text-xs">
              {fac.map((f) => (
                <li key={f.label}>
                  {f.label} <span className="text-foreground tabular-nums">{f.pct} %</span>
                </li>
              ))}
            </ul>
          )}
          <p className="text-muted-foreground text-xs">
            Garmin&apos;s sleep and HRV factors stay empty until it has enough nights from the new
            watch. Odeda scores from its own sleep, HRV, load and resting heart rate.
          </p>
        </section>

        <section className={card}>
          <h2 className="text-lg font-semibold">Load balance, last 4 weeks</h2>
          {v.load_balance && typeof v.load_balance.balance_feedback === "string" && (
            <p className="text-sm">{humanize(v.load_balance.balance_feedback)}</p>
          )}
          <ul className="flex flex-col gap-3">
            {balance.map((b) => (
              <li key={b.label} className="flex flex-col gap-1">
                <div className="flex items-baseline justify-between text-sm">
                  <span>{b.label}</span>
                  <span className="text-muted-foreground text-xs tabular-nums">
                    {Math.round(b.value)} · target {b.min}–{b.max}
                  </span>
                </div>
                <div className="bg-muted relative h-3 rounded-full">
                  <span
                    className="bg-primary/25 absolute inset-y-0 rounded-full"
                    style={{
                      left: `${b.targetFromPct}%`,
                      width: `${b.targetToPct - b.targetFromPct}%`,
                    }}
                    aria-hidden
                  />
                  <span
                    className={cn(
                      "absolute inset-y-0 left-0 rounded-full",
                      b.state === "in" ? "bg-status-good" : "bg-status-warning",
                    )}
                    style={{ width: `${b.valuePct}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
          <p className="text-muted-foreground text-xs">
            The pale band is Garmin&apos;s target range. Green is inside it, amber outside.
          </p>
        </section>
      </div>

      {(sleep || battery.length > 0) && (
        <div className="grid gap-6 lg:grid-cols-2">
          {sleep && (
            <section className={card}>
              <h2 className="text-lg font-semibold">Sleep need</h2>
              <div className="text-lg font-semibold">{sleep.need} tonight</div>
              {sleep.lastNight && <p className="text-sm">{sleep.lastNight}.</p>}
              {sleep.bedtime && (
                <p className="text-muted-foreground text-sm">
                  Bedtime Garmin suggests: {sleep.bedtime}.
                </p>
              )}
              {sleep.why && <p className="text-muted-foreground text-sm">Moved by: {sleep.why}.</p>}
              {sleep.learning && (
                <p className="text-muted-foreground text-xs">
                  Garmin is still learning your best sleep window, so it gives no ideal bedtime yet.
                </p>
              )}
            </section>
          )}
          {battery.length > 0 && (
            <section className={card}>
              <h2 className="text-lg font-semibold">What moved Body Battery</h2>
              <ul className="flex flex-col gap-1.5 text-sm">
                {battery.map((b) => (
                  <li
                    key={`${b.day}-${b.title}`}
                    className="flex items-baseline justify-between gap-3"
                  >
                    <span>
                      {b.title}
                      <span className="text-muted-foreground text-xs"> · {formatDate(b.day)}</span>
                      {b.feedback && (
                        <span className="text-muted-foreground text-xs"> · {b.feedback}</span>
                      )}
                    </span>
                    <span className="font-medium tabular-nums">{b.impact}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      )}

      {zones && (
        <section className={card}>
          <h2 className="text-lg font-semibold">Heart-rate zones</h2>
          <p className="text-muted-foreground text-sm">{setupSummary(zones)}</p>
          <ul className="grid grid-cols-2 gap-x-8 gap-y-2 text-sm sm:grid-cols-5">
            {zoneBands(zones).map((band) => (
              <li key={band.zone} className="flex items-center gap-2">
                <span
                  aria-hidden
                  className="inline-block h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: hrZoneColor(tokens, band.zone) }}
                />
                <span>Zone {band.zone}</span>
                <span className="text-muted-foreground tabular-nums">{formatBand(band)}</span>
              </li>
            ))}
          </ul>
          {changes.length > 1 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="text-muted-foreground text-left text-xs">
                  <tr>
                    <th className="py-1 pr-4 font-normal">Seen from</th>
                    <th className="py-1 pr-4 font-normal">Threshold</th>
                    <th className="py-1 pr-4 font-normal">Zone floors (bpm)</th>
                    <th className="py-1 font-normal">Moved</th>
                  </tr>
                </thead>
                <tbody>
                  {changes.map((c) => (
                    <tr key={c.sinceDay} className="border-t">
                      <td className="py-2 pr-4">{formatDate(c.sinceDay)}</td>
                      <td className="py-2 pr-4 tabular-nums">{formatHeartRate(c.thresholdHr)}</td>
                      <td className="py-2 pr-4 tabular-nums">{c.floors}</td>
                      <td className="text-muted-foreground py-2 text-xs">
                        {c.moved ?? "first seen"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-muted-foreground text-xs">
              Unchanged since Odeda first saw it on {formatDate(zones.sinceDay)}. Garmin does not
              date its settings, so a change shows from the sync that noticed it.
            </p>
          )}
          <p className="text-muted-foreground text-xs">
            Each run is counted against the setup in force that day, so Zone 3 means the same heart
            rates it did then.
          </p>
        </section>
      )}

      {reads.length > 0 && (
        <section className={card}>
          <h2 className="text-lg font-semibold">Other Garmin numbers</h2>
          <dl className="grid grid-cols-2 gap-x-8 gap-y-5 sm:grid-cols-3 lg:grid-cols-6">
            {reads.map((r) => (
              <div key={r.label} className="flex flex-col gap-0.5">
                <dt className="text-muted-foreground text-xs">{r.label}</dt>
                <dd className="text-lg font-semibold tabular-nums">{r.value}</dd>
                <dd className="text-muted-foreground text-xs">as of {formatDate(r.day)}</dd>
              </div>
            ))}
          </dl>
        </section>
      )}
    </div>
  );
}
