import { useCatchup } from "@/api/queries/usePlan";
import { Skeleton } from "@/components/ui/skeleton";
import {
  catchupHeadline,
  longRunLine,
  progressLine,
  roleNote,
  rulesLine,
  sessionLine,
  shortfallLine,
  SUGGESTION_NOTE,
  thisWeekLine,
  warningText,
} from "@/features/plan/catchupView";
import { distanceUnit, formatDate, formatKmBare } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * A catch-up path to race day: what to run each remaining week, from what was really run.
 * It is labelled a suggestion because Odeda reads and judges a plan; it does not coach.
 */
export function CatchupCard() {
  const query = useCatchup();
  if (query.isPending) return <Skeleton className="h-72 rounded-2xl" />;
  if (query.error) return null;
  const c = query.data;
  // With no race there is nothing to be ready for; the card has no use to show.
  if (c.status === "no_race") return null;

  const shortfall = shortfallLine(c);
  const longRun = longRunLine(c);
  const progress = progressLine(c);
  const thisWeek = thisWeekLine(c);

  return (
    <section className="bg-card shadow-card flex flex-col gap-5 rounded-2xl border p-7">
      <header className="flex flex-col gap-1">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <h2 className="text-xl font-semibold tracking-tight">A catch-up path to race day</h2>
          <span className="text-muted-foreground rounded-full border px-2 py-0.5 text-xs">
            Suggestion
          </span>
        </div>
        <p className="text-muted-foreground text-sm">{catchupHeadline(c)}</p>
      </header>

      {c.status === "ok" && (
        <>
          {progress && <p className="text-sm">{progress}</p>}
          {c.warnings.length > 0 && (
            <ul className="flex flex-col gap-2">
              {c.warnings.map((w) => (
                <li key={w.code} className="bg-muted/60 rounded-xl px-4 py-3 text-sm">
                  {warningText(w)}
                </li>
              ))}
            </ul>
          )}
          {shortfall && (
            <p className={cn("text-sm", c.shortfall && !c.shortfall.reaches_plan && "font-medium")}>
              {shortfall}
            </p>
          )}
          {longRun && <p className="text-sm">{longRun}</p>}

          <div className="flex flex-col">
            <div className="text-muted-foreground flex gap-4 pb-2 text-xs">
              <span className="w-28 shrink-0">Week of</span>
              <span className="w-28 shrink-0 text-right">Run {distanceUnit()}</span>
              <span className="w-28 shrink-0 text-right">Long run</span>
              <span className="grow" />
            </div>
            <ol className="flex flex-col divide-y">
              {c.weeks.map((week) => (
                <li key={week.week} className="py-3 first:pt-0 last:pb-0">
                  <details open={week.is_current}>
                    <summary className="flex cursor-pointer items-baseline gap-4 text-sm">
                      <span className="w-28 shrink-0 font-medium">
                        {formatDate(week.start)}
                        {week.is_current && (
                          <span className="text-muted-foreground font-normal"> · now</span>
                        )}
                        {week.is_race_week && (
                          <span className="text-muted-foreground font-normal"> · race</span>
                        )}
                      </span>
                      <span className="w-28 shrink-0 text-right tabular-nums">
                        {formatKmBare(week.path_km)}
                        {week.path_km !== week.plan_km && (
                          <span className="text-muted-foreground">
                            {" "}
                            of {formatKmBare(week.plan_km)}
                          </span>
                        )}
                      </span>
                      <span className="w-28 shrink-0 text-right tabular-nums">
                        {week.long_path_km === null ? "–" : formatKmBare(week.long_path_km)}
                        {week.long_path_km !== null && week.long_path_km !== week.long_plan_km && (
                          <span className="text-muted-foreground">
                            {" "}
                            of {formatKmBare(week.long_plan_km)}
                          </span>
                        )}
                      </span>
                    </summary>
                    <ul className="text-muted-foreground mt-2 flex flex-col gap-1 pl-1 text-sm">
                      {week.sessions.map((s) => {
                        const note = roleNote(s.role);
                        return (
                          <li key={`${s.day}-${s.title}`} className="flex flex-wrap gap-x-2">
                            <span className={cn(s.role === "key" && "text-foreground font-medium")}>
                              {sessionLine(s)}
                            </span>
                            {note && <span className="text-xs">· {note}</span>}
                          </li>
                        );
                      })}
                    </ul>
                  </details>
                </li>
              ))}
            </ol>
          </div>

          {thisWeek && <p className="text-muted-foreground text-sm">{thisWeek}</p>}
          <p className="text-muted-foreground text-xs">{rulesLine(c)}</p>
        </>
      )}
      <p className="text-muted-foreground text-xs">{SUGGESTION_NOTE}</p>
    </section>
  );
}
