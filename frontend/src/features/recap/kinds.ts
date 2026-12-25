// Which sports a recap keeps: worked out apart from the buttons, so it can be tested.
import type { RecapActivity } from "@/api/adapters";
import { RECAP_KINDS, type RecapKind } from "@/features/recap/recapModel";
import { activityKind } from "@/lib/activityKind";

/** How many of each kind there are. */
export function countKinds(activities: readonly RecapActivity[]): Record<RecapKind, number> {
  const counts = { run: 0, ride: 0, walk: 0 };
  for (const a of activities) {
    const kind = activityKind(a.type);
    if (kind === "run" || kind === "ride" || kind === "walk") counts[kind] += 1;
  }
  return counts;
}

/** The picked kinds the year has; all it has when it has none of them. */
export function usableKinds(
  picked: readonly RecapKind[],
  counts: Record<RecapKind, number>,
): RecapKind[] {
  const present = RECAP_KINDS.filter((kind) => counts[kind] > 0);
  const kept = present.filter((kind) => picked.includes(kind));
  return kept.length ? kept : present.length ? present : [...RECAP_KINDS];
}

/** Picking `kind` on or off, never leaving none. */
export function toggleKind(picked: readonly RecapKind[], kind: RecapKind): RecapKind[] {
  if (!picked.includes(kind)) return RECAP_KINDS.filter((k) => k === kind || picked.includes(k));
  return picked.length > 1 ? picked.filter((k) => k !== kind) : [...picked];
}
