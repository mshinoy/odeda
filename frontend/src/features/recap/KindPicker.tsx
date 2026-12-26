// Which sports go in the video: runs, rides and walks, in any mix. A kind the year has none of
// cannot be picked, and the last one picked cannot be dropped.
import type { CSSProperties } from "react";
import { recapColors } from "@/design/tokens";
import { toggleKind } from "@/features/recap/kinds";
import { RECAP_KINDS, type RecapKind } from "@/features/recap/recapModel";

const LABEL: Record<RecapKind, string> = { run: "Runs", ride: "Rides", walk: "Walks" };

export function KindPicker({
  counts,
  value,
  onChange,
  className = "",
}: {
  counts: Record<RecapKind, number>;
  value: readonly RecapKind[];
  onChange: (kinds: RecapKind[]) => void;
  className?: string;
}) {
  return (
    <div role="group" aria-label="Sports in the video" className={`flex gap-2 ${className}`}>
      {RECAP_KINDS.map((kind) => {
        const on = value.includes(kind);
        const none = counts[kind] === 0;
        return (
          <button
            key={kind}
            type="button"
            aria-pressed={on}
            disabled={none || (on && value.length === 1)}
            title={none ? `No ${LABEL[kind].toLowerCase()} this year` : undefined}
            onClick={() => onChange(toggleKind(value, kind))}
            className="display flex items-center gap-2 rounded-full border-2 px-4 py-1.5 text-lg transition disabled:cursor-not-allowed aria-pressed:border-[var(--kind)] aria-pressed:bg-[var(--kind)] aria-pressed:text-black [&:disabled:not([aria-pressed=true])]:opacity-40"
            style={{ "--kind": recapColors.dark[kind] } as CSSProperties}
          >
            <span aria-hidden>{on ? "✓" : "+"}</span>
            {LABEL[kind]}
            <span className="text-sm opacity-70">{counts[kind]}</span>
          </button>
        );
      })}
    </div>
  );
}
