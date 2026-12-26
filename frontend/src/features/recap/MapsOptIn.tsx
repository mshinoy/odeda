// The one place a recap reaches outside the browser: real maps under the dial. On unless turned
// off, and the words say what they send, and to whom.
import { mapsNotice, tilesAvailable } from "@/features/recap/dialTiles";

export function MapsOptIn({ on, onChange }: { on: boolean; onChange: (on: boolean) => void }) {
  if (!tilesAvailable()) return null;
  return (
    <div className="bg-card flex max-w-xl flex-col gap-1 rounded-xl border p-3 text-sm">
      <label className="flex cursor-pointer items-center gap-2 font-medium">
        <input
          type="checkbox"
          checked={on}
          onChange={(e) => onChange(e.target.checked)}
          className="size-4 accent-[var(--primary)]"
        />
        Real maps under the dial
      </label>
      <p className="text-muted-foreground text-xs">{mapsNotice()}</p>
    </div>
  );
}
