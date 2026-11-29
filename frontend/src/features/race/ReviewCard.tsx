import type { RaceReview } from "@/api/queries/usePlan";
import { recoveryWithDates } from "@/features/race/reviewView";
import { formatDate, formatDuration, formatWeekday } from "@/lib/format";

/**
 * After the race: the result against the finish range kept before the start, then a
 * recovery block. Shown on Today for three weeks, then it leaves.
 */
export function ReviewCard({ review }: { review: RaceReview }) {
  if (!review.race) return null;
  const race = review.race;
  const days = review.recovery ? recoveryWithDates(race.date, review.recovery.plan) : [];

  return (
    <section className="bg-card shadow-card flex flex-col gap-3 rounded-2xl border px-6 py-4">
      <div className="flex flex-col gap-1">
        <span className="text-muted-foreground text-sm">
          {race.name} · {formatDate(race.date)}
        </span>
        {review.result && (
          <span className="text-3xl leading-tight font-semibold tracking-tight">
            {formatDuration(review.result.seconds)}
          </span>
        )}
        <ul className="text-ink-secondary text-sm">
          {review.lines.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      </div>

      {review.recovery && (
        <div className="flex flex-col gap-1 border-t pt-3">
          <h2 className="text-base font-semibold">
            Recovery{" "}
            <span className="text-muted-foreground text-sm font-normal">
              {review.recovery.days} days, then back to the plan
            </span>
          </h2>
          <ul className="grid gap-x-6 text-sm sm:grid-cols-2">
            {days.map((d) => (
              <li key={d.offset} className="flex gap-2">
                <span className="text-muted-foreground w-10 shrink-0">{formatWeekday(d.day)}</span>
                <span>{d.title}</span>
              </li>
            ))}
          </ul>
          <span className="text-muted-foreground text-xs">{review.recovery.note}</span>
        </div>
      )}
    </section>
  );
}
