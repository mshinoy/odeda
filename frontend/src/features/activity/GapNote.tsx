import type { ActivityGap } from "@/api/adapters";
import { Button } from "@/components/ui/button";
import { gapNote } from "@/features/activity/gapNote";
import type { ActivityKind } from "@/lib/activityKind";

interface GapNotesProps {
  gaps: readonly ActivityGap[];
  kind: ActivityKind;
  /** Index of the gap being drawn, if any, and how many clicks it has so far. */
  drawing: { index: number; clicks: number } | null;
  saving: boolean;
  error: string | null;
  onDraw: (index: number) => void;
  onUndo: () => void;
  onSave: () => void;
  onCancel: () => void;
  onRemove: (index: number) => void;
}

/**
 * One line per recording gap under the map: what was missed, and what is only a guess.
 * Each can be drawn by hand, which replaces the guess with the owner's own path.
 */
export function GapNotes({
  gaps,
  kind,
  drawing,
  saving,
  error,
  onDraw,
  onUndo,
  onSave,
  onCancel,
  onRemove,
}: GapNotesProps) {
  if (gaps.length === 0) return null;
  return (
    <ul className="flex flex-col gap-3">
      {gaps.map((gap, i) => {
        const note = gapNote(gap, kind);
        const active = drawing?.index === i;
        return (
          <li key={gap.beforeElapsedS} className="flex flex-col gap-2">
            <div className="text-ink-secondary flex items-start gap-3 text-sm">
              <span
                className="border-ink-secondary mt-2 w-6 shrink-0 border-t-2 border-dashed"
                aria-hidden
              />
              <span>
                <span className="text-foreground font-medium">{note.heading}.</span> {note.detail}
              </span>
            </div>
            {active ? (
              <div className="ml-9 flex flex-wrap items-center gap-2 text-sm">
                <span className="text-ink-secondary">
                  Click the map along the way you went
                  {drawing.clicks > 0
                    ? ` (${drawing.clicks} point${drawing.clicks === 1 ? "" : "s"})`
                    : ""}
                  .
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={drawing.clicks === 0}
                  onClick={onUndo}
                >
                  Undo
                </Button>
                <Button size="sm" disabled={drawing.clicks === 0 || saving} onClick={onSave}>
                  Save path
                </Button>
                <Button size="sm" variant="ghost" onClick={onCancel}>
                  Cancel
                </Button>
                {error && <span className="text-destructive">{error}</span>}
              </div>
            ) : (
              <div className="ml-9 flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={drawing !== null}
                  onClick={() => onDraw(i)}
                >
                  {gap.estimate?.drawn ? "Redraw the path" : "Draw the path"}
                </Button>
                {gap.estimate?.drawn && (
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={drawing !== null || saving}
                    onClick={() => onRemove(i)}
                  >
                    Remove my drawing
                  </Button>
                )}
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
