// How long the video is: the style's own length, or a round number of seconds. A length the
// year is too busy or too quiet for is greyed out, and the reason is written out below, since
// a phone shows no tooltips.
import { recapDuration, type RecapLook } from "@/features/recap/drawRecap";
import { lengthProblem, usableLength } from "@/features/recap/lengths";
import { LENGTHS, STYLES } from "@/features/recap/options";
import type { RecapLength } from "@/features/recap/pacing";
import type { RecapModel } from "@/features/recap/recapModel";

const listed = new Intl.ListFormat("en", { type: "conjunction" });

export function LengthPicker({
  model,
  look,
  onPick,
}: {
  model: RecapModel;
  /** With the length asked for, whether or not it can be had. */
  look: RecapLook;
  onPick: (length: RecapLength) => void;
}) {
  const { style, length: wanted = "auto" } = look;
  const used = usableLength(model, look);
  const auto = recapDuration(model, { style });
  const count = model.items.length;
  const activities = `${count} ${count === 1 ? "activity" : "activities"}`;
  const name = STYLES.find(([key]) => key === style)?.[1] ?? "this style";
  const problems = LENGTHS.map((length) => ({
    length,
    problem: lengthProblem(model, style, length),
  }));
  const seconds = (problem: "too short" | "too long") =>
    listed.format(problems.filter((p) => p.problem === problem).map((p) => `${p.length} s`));
  const [short, long] = [seconds("too short"), seconds("too long")];
  return (
    <div className="flex max-w-full flex-col items-center gap-2">
      <div
        role="radiogroup"
        aria-label="Length"
        className="flex flex-wrap items-center justify-center gap-2"
      >
        <span aria-hidden className="display text-muted-foreground text-lg">
          Length
        </span>
        {problems.map(({ length, problem }) => (
          <button
            key={length}
            type="button"
            role="radio"
            aria-checked={used === length}
            disabled={problem !== null}
            onClick={() => onPick(length)}
            className="display aria-checked:bg-foreground aria-checked:text-background aria-checked:border-foreground rounded-full border-2 px-3 py-1 text-lg transition disabled:cursor-not-allowed disabled:opacity-40"
          >
            {length === "auto" ? `Auto (${auto} s)` : `${length} s`}
          </button>
        ))}
      </div>
      {(short || long) && (
        <p role="status" className="text-muted-foreground max-w-md text-center text-xs">
          {short && `${short}: too short to show ${activities} one by one in ${name}. `}
          {long && `${long}: too long for ${activities}. `}
          {used !== wanted && `You picked ${wanted} s, so this one is on Auto, ${auto} s.`}
        </p>
      )}
    </div>
  );
}
