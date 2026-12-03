import type { RunWalkSummary } from "@/api/adapters";
import { useTokens } from "@/design/theme";
import { driftLine, headline, steadiness, strip } from "@/features/activity/runWalk";

/**
 * Garmin's own run/walk detection for the run: what was run and walked, and how steady and
 * how drifting it was. It describes the stretches; it does not know what was meant (that
 * is a question for the athlete, or the plan).
 */
export function RunWalkPanel({ data }: { data: RunWalkSummary }) {
  const tokens = useTokens();
  const segments = strip(data);
  const drift = driftLine(data);
  return (
    <section className="bg-card shadow-card flex flex-col gap-3 rounded-2xl border p-5">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-lg font-semibold">Run and walk</h2>
        <span className="text-muted-foreground text-xs">{data.pattern}</span>
      </div>
      <p className="text-sm">{headline(data)}</p>
      <div
        className="flex h-4 w-full overflow-hidden rounded-full"
        role="img"
        aria-label="Each run and walk stretch, as wide as it lasted"
      >
        {segments.map((s, i) => (
          <div
            // The stretches have no id and never reorder.
            key={i}
            title={s.title}
            className="h-full border-r border-r-[var(--color-card,#fff)] last:border-r-0"
            style={{
              width: `${s.widthPct}%`,
              // Running is the app's run colour everywhere; walking is the lightest zone blue.
              backgroundColor: s.kind === "run" ? tokens.kind.run : tokens.hrZones[0],
            }}
          />
        ))}
      </div>
      <p className="text-muted-foreground text-xs">
        Orange for running, blue for walking. Garmin works these out from how you moved, so at a slow
        running pace it can cut one run into several short stretches.
      </p>
      <p className="text-sm">{steadiness(data)}</p>
      {drift && <p className="text-sm">{drift}</p>}
    </section>
  );
}
