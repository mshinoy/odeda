import type { RunWalkSummary } from "@/api/adapters";
import { useTokens } from "@/design/theme";
import { driftLine, duration, headline, steadiness, steps, totals } from "@/features/activity/runWalk";

const W = 1000;
const H = 150;
const LEFT = 52;
const RIGHT = 8;
const BASE = 118;
// A run reaches the lower line and a walk the upper one, as in Garmin Connect's own view.
const RUN_TOP = 70;
const WALK_TOP = 22;

/**
 * Garmin's own run/walk detection for the run: the time spent on each, a step chart over the
 * session, and how steady and how drifting it was. It describes the stretches; it does not
 * know what was meant (that is a question for the athlete, or the plan).
 */
export function RunWalkPanel({ data }: { data: RunWalkSummary }) {
  const tokens = useTokens();
  const run = tokens.kind.run;
  const walk = tokens.hrZones[0];
  const drift = driftLine(data);
  const sum = totals(data);
  const bars = steps(data);
  const span = W - LEFT - RIGHT;
  const x = (s: number) => LEFT + (sum.totalS > 0 ? (s / sum.totalS) * span : 0);
  const ticks = [0, 0.2, 0.4, 0.6, 0.8, 1].map((f) => f * sum.totalS);
  return (
    <section className="bg-card shadow-card flex flex-col gap-3 rounded-2xl border p-5">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-lg font-semibold">Run and walk</h2>
        <span className="text-muted-foreground text-xs">{data.pattern}</span>
      </div>
      <div className="grid grid-cols-2 gap-4">
        <div className="border-t pt-2">
          <p className="text-2xl font-medium tabular-nums">{duration(sum.runS)}</p>
          <p className="text-muted-foreground text-sm">Run time</p>
        </div>
        <div className="border-t pt-2">
          <p className="text-2xl font-medium tabular-nums">{duration(sum.walkS)}</p>
          <p className="text-muted-foreground text-sm">Walk time</p>
        </div>
      </div>
      <p className="text-sm">{headline(data)}</p>
      <svg
        viewBox={`0 0 ${W} ${H + 24}`}
        className="w-full"
        role="img"
        aria-label="Each run and walk stretch over the session: a run is the lower step, a walk the higher one"
      >
        {[WALK_TOP, RUN_TOP].map((y) => (
          <line key={y} x1={LEFT} x2={W - RIGHT} y1={y} y2={y} stroke={tokens.gridline} strokeWidth={1} />
        ))}
        <text x={LEFT - 8} y={WALK_TOP + 4} textAnchor="end" fontSize={13} fill={tokens.inkMuted}>Walk</text>
        <text x={LEFT - 8} y={RUN_TOP + 4} textAnchor="end" fontSize={13} fill={tokens.inkMuted}>Run</text>
        {bars.map((b, i) => {
          const top = b.kind === "run" ? RUN_TOP : WALK_TOP;
          return (
            <rect
              // The stretches have no id and never reorder.
              key={i}
              x={x(b.startS)}
              y={top}
              width={Math.max(x(b.startS + b.seconds) - x(b.startS), 0.6)}
              height={BASE - top}
              fill={b.kind === "run" ? run : walk}
            >
              <title>{b.title}</title>
            </rect>
          );
        })}
        <line x1={LEFT} x2={W - RIGHT} y1={BASE} y2={BASE} stroke={tokens.axis} strokeWidth={1} />
        {ticks.map((t, i) => (
          <text
            key={i}
            x={x(t)}
            y={BASE + 18}
            fontSize={12}
            fill={tokens.inkMuted}
            textAnchor={i === 0 ? "start" : i === ticks.length - 1 ? "end" : "middle"}
          >
            {duration(t)}
          </text>
        ))}
      </svg>
      <div className="text-muted-foreground flex flex-wrap items-center gap-x-5 gap-y-1 text-xs">
        <span className="flex items-center gap-1.5">
          <span className="inline-block size-2.5 rounded-full" style={{ backgroundColor: run }} /> Run
        </span>
        <span className="flex items-center gap-1.5">
          <span className="inline-block size-2.5 rounded-full" style={{ backgroundColor: walk }} /> Walk
        </span>
        <span>
          Garmin works these out from how you moved, so at a slow running pace it can cut one run
          into several short stretches.
        </span>
      </div>
      <p className="text-sm">{steadiness(data)}</p>
      {drift && <p className="text-sm">{drift}</p>}
    </section>
  );
}
