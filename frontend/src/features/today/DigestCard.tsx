import type { Digest } from "@/api/queries/usePlan";
import { formatDate } from "@/lib/format";

/** Last finished week against the plan: a heading and a few plain lines. */
export function DigestCard({ digest }: { digest: Digest }) {
  if (digest.lines.length === 0) return null;
  return (
    <section className="bg-card shadow-card flex flex-col gap-1 rounded-2xl border px-6 py-3">
      <h2 className="text-base font-semibold">
        Last week{" "}
        <span className="text-muted-foreground text-sm font-normal">
          {formatDate(digest.start)} – {formatDate(digest.end)}
        </span>
      </h2>
      <ul className="text-sm">
        {digest.lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </section>
  );
}
