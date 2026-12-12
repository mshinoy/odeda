import { useRef, useState } from "react";
import {
  useFollowPlanTable,
  usePlanTableCurrent,
  usePreviewPlanTable,
  useStopPlanTable,
  type PlanTableSummary,
} from "@/api/queries/usePlan";
import { NativeSelect } from "@/components/NativeSelect";
import { SectionCard } from "@/components/SectionCard";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  emptyGrid,
  gridToText,
  planDayLabel,
  previewLines,
  sportsPhrase,
  textToGrid,
  WEEKDAYS,
  withDay,
} from "@/features/plan/tableView";
import { formatDate, formatKm } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * Follow a plan: paste the table of a plan you follow (Hal Higdon's, for one) and the app
 * fits it to your week. While it is on it is the main focus; the calendar goes on being
 * judged for the sports it does not cover, and comes back by itself when the plan ends.
 *
 * Two steps, like uploading: the first shows where every session landed and every cell it
 * could not read, and writes nothing; the second, after you have read it, follows the plan.
 * Where a weekday landed can be changed in the preview, and the preview is made again.
 */
export function FollowPlanCard() {
  const current = usePlanTableCurrent();
  const previewing = usePreviewPlanTable();
  const following = useFollowPlanTable();
  const stopping = useStopPlanTable();
  const [text, setText] = useState("");
  const [name, setName] = useState("");
  const [raceDate, setRaceDate] = useState("");
  const [day, setDay] = useState("");
  const [preview, setPreview] = useState<PlanTableSummary | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  // The table can be typed in cells instead of pasted; the text stays the one source.
  const [grid, setGrid] = useState<string[][] | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const changeText = (next: string) => {
    setText(next);
    setPreview(null);
  };
  const editGrid = (next: string[][]) => {
    setGrid(next);
    changeText(gridToText(next));
  };
  const openFile = (file: File | undefined) => {
    if (!file) return;
    if (file.size > 400_000) {
      setProblem("That file is too big to be a training plan.");
      return;
    }
    setProblem(null);
    void file.text().then((t) => {
      setGrid(null);
      changeText(t);
    });
  };

  const args = (layout: Record<string, number> | null) => ({
    text,
    name,
    raceDate,
    effectiveDay: day,
    layout,
  });

  const runPreview = (layout: Record<string, number> | null = null, effectiveDay = day) => {
    setProblem(null);
    previewing.mutate(
      { ...args(layout), effectiveDay },
      {
        onSuccess: setPreview,
        onError: (e) => {
          setPreview(null);
          setProblem(e.message);
        },
      },
    );
  };

  const confirm = () => {
    if (!preview) return;
    following.mutate(
      args(Object.fromEntries(preview.layout.map((r) => [String(r.plan_weekday), r.my_weekday]))),
      {
        onSuccess: () => {
          setText("");
          setPreview(null);
        },
        onError: (e) => setProblem(e.message),
      },
    );
  };

  const plans = current.data ?? [];
  const lines = preview ? previewLines(preview) : [];

  return (
    <SectionCard
      title="Follow a plan"
      question="Follow Hal Higdon's, or any plan, with your own week fitted around it."
    >
      {plans.map((plan) => (
        <div
          key={plan.id}
          className="bg-muted/50 flex flex-col gap-2 rounded-xl border p-4 text-sm"
        >
          <span className="font-medium">
            {plan.name} · week {plan.week} of {plan.weeks}
          </span>
          <span className="text-muted-foreground">
            From {formatDate(plan.start_day)} to {formatDate(plan.end_day)}
            {plan.goal_day ? `, goal race ${formatDate(plan.goal_day)}` : ""}. It is the main focus
            for {sportsPhrase(plan.sports)}; your calendar still judges what it does not cover, and
            takes over again after it.
          </span>
          <span className="text-muted-foreground">
            Your days:{" "}
            {Object.entries(plan.layout)
              .map(([from, to]) => `${from} → ${to}`)
              .join(", ")}
          </span>
          <Button
            size="sm"
            variant="outline"
            className="self-start"
            disabled={stopping.isPending}
            onClick={() => stopping.mutate(plan.id)}
          >
            Stop following it
          </Button>
        </div>
      ))}
      {stopping.error && <p className="text-destructive text-sm">{stopping.error.message}</p>}

      <div className="flex flex-col gap-3">
        <p className="text-muted-foreground text-sm">
          {plans.length > 0
            ? "Paste another plan: one for the same sports replaces the one above from a day you choose, one for other sports runs beside it."
            : "Paste the plan's table: a row per week, the week number then Monday to Sunday. Anything after the last week is ignored."}{" "}
          Distances need a unit (<code>4.8 km</code>, <code>3 mi</code>). Earlier weeks keep what
          they were judged against, and nothing is deleted.
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileInput}
            type="file"
            accept=".csv,.tsv,.txt,text/csv,text/plain"
            className="hidden"
            aria-label="Choose a plan file"
            onChange={(e) => {
              openFile(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
          <Button size="sm" variant="outline" onClick={() => fileInput.current?.click()}>
            Choose a file…
          </Button>
          {grid === null ? (
            <Button
              size="sm"
              variant="outline"
              disabled={textToGrid(text) === null}
              onClick={() => setGrid(textToGrid(text))}
            >
              Edit as a table
            </Button>
          ) : (
            <Button size="sm" variant="outline" onClick={() => setGrid(null)}>
              Back to text
            </Button>
          )}
          <span className="text-muted-foreground text-xs">
            A table (a row per week), or a file with a row per session:{" "}
            <code>week,day,session</code> or dated rows from a training site.
          </span>
        </div>
        {grid === null ? (
          <textarea
            value={text}
            onChange={(e) => changeText(e.target.value)}
            rows={6}
            spellCheck={false}
            placeholder={
              "Week\tMon\tTue\tWed\tThu\tFri\tSat\tSun\n1\tRest\t4.8 km run\t3.2 km run or cross\t..."
            }
            aria-label="The plan's table"
            className="border-input bg-background w-full rounded-lg border p-3 font-mono text-xs"
          />
        ) : (
          <div className="flex flex-col gap-2">
            <div className="overflow-x-auto">
              <table className="min-w-full text-xs">
                <thead>
                  <tr>
                    <th className="text-muted-foreground px-1 text-left font-normal">Week</th>
                    {WEEKDAYS.map((d) => (
                      <th key={d} className="text-muted-foreground px-1 text-left font-normal">
                        {d.slice(0, 3)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {grid.map((week, wi) => (
                    <tr key={wi}>
                      <td className="text-muted-foreground px-1">{wi + 1}</td>
                      {week.map((cell, di) => (
                        <td key={di} className="p-0.5">
                          <Input
                            value={cell}
                            placeholder="Rest"
                            aria-label={`Week ${wi + 1}, ${WEEKDAYS[di]}`}
                            onChange={(e) =>
                              editGrid(
                                grid.map((r, i) =>
                                  i === wi ? r.map((c, j) => (j === di ? e.target.value : c)) : r,
                                ),
                              )
                            }
                            className="h-8 w-28 text-xs"
                          />
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="ghost"
                disabled={grid.length >= 60}
                onClick={() => editGrid([...grid, ...emptyGrid(1)])}
              >
                Add a week
              </Button>
              <Button
                size="sm"
                variant="ghost"
                disabled={grid.length <= 1}
                onClick={() => editGrid(grid.slice(0, -1))}
              >
                Remove the last week
              </Button>
            </div>
          </div>
        )}
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-muted-foreground">Name</span>
            <Input value={name} onChange={(e) => setName(e.target.value)} className="w-52" />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-muted-foreground">Race date (blank: your calendar's race)</span>
            <Input
              type="date"
              value={raceDate}
              onChange={(e) => {
                setRaceDate(e.target.value);
                setPreview(null);
              }}
              className="w-auto"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-muted-foreground">Takes over from (blank: next Monday)</span>
            <Input
              type="date"
              value={day}
              onChange={(e) => {
                setDay(e.target.value);
                setPreview(null);
              }}
              className="w-auto"
            />
          </label>
          <Button
            size="sm"
            variant="outline"
            disabled={text.trim() === "" || previewing.isPending}
            onClick={() => runPreview()}
          >
            {previewing.isPending ? "Reading…" : "Preview"}
          </Button>
        </div>
        {problem && <p className="text-destructive text-sm">{problem}</p>}
      </div>

      {preview && (
        <div className="flex flex-col gap-4 border-t pt-5">
          <span className="text-sm font-medium">
            {preview.name} · {preview.weeks} weeks · peak {formatKm(preview.peak_run_km)} a week
          </span>
          <ul className="flex flex-col gap-1 text-sm">
            {lines.map((l) => (
              <li key={l.text} className={cn(l.warning && "text-status-warning font-medium")}>
                {l.text}
              </li>
            ))}
          </ul>

          {preview.skipped_before > 0 && (
            <div className="bg-muted/50 flex flex-col gap-2 rounded-xl border p-3 text-sm">
              <span>
                Want the plan's own numbers for the earlier weeks too? Take over from its first week
                instead. Those weeks are then judged again against the plan, so their planned
                distances and adherence change.
              </span>
              <Button
                size="sm"
                variant="outline"
                className="self-start"
                onClick={() => {
                  setDay(preview.week1_monday);
                  runPreview(
                    Object.fromEntries(
                      preview.layout.map((r) => [String(r.plan_weekday), r.my_weekday]),
                    ),
                    preview.week1_monday,
                  );
                }}
              >
                Take over from {formatDate(preview.week1_monday)}
              </Button>
            </div>
          )}

          <div className="flex flex-col gap-2">
            <span className="text-sm font-medium">Where each day of the plan lands</span>
            <table className="w-full max-w-md text-sm">
              <tbody>
                {preview.layout.map((row) => (
                  <tr key={row.plan_weekday} className="border-t">
                    <td className="py-1.5">{planDayLabel(row)}</td>
                    <td className="py-1.5 text-right">
                      <NativeSelect
                        aria-label={`Where the plan's ${row.plan_day} lands`}
                        value={row.my_weekday}
                        onChange={(e) =>
                          runPreview(
                            withDay(preview.layout, row.plan_weekday, Number(e.target.value)),
                          )
                        }
                      >
                        {WEEKDAYS.map((w, i) => (
                          <option key={w} value={i}>
                            {w}
                          </option>
                        ))}
                      </NativeSelect>
                    </td>
                    <td className="text-muted-foreground py-1.5 pl-3 text-xs">{row.note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex flex-col gap-1">
            <span className="text-sm font-medium">The first week, as it would land</span>
            <ul className="text-sm">
              {preview.sample_week.sessions.map((s) => (
                <li key={s.day} className="flex gap-3">
                  <span className="text-muted-foreground w-24 shrink-0">
                    {s.weekday} {formatDate(s.day)}
                  </span>
                  <span>
                    {s.text}
                    {s.placed !== "mapped" && (
                      <span className="text-muted-foreground">
                        {s.placed === "nearest"
                          ? " · placed by me, check it"
                          : " · moved to the race date"}
                      </span>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          {preview.unreadable.length > 0 && (
            <div className="flex flex-col gap-1">
              <span className="text-status-warning text-sm font-medium">
                Cells I could not read (left out, not guessed)
              </span>
              <ul className="text-sm">
                {preview.unreadable.map((u) => (
                  <li key={`${u.week}-${u.weekday}`}>
                    Week {u.week}, {u.weekday}: “{u.text}” — {u.why}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <Button size="sm" disabled={!!preview.refused || following.isPending} onClick={confirm}>
              {following.isPending
                ? "Following…"
                : `Follow it from ${formatDate(preview.effective_day)}`}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setPreview(null)}>
              Cancel
            </Button>
          </div>
        </div>
      )}
    </SectionCard>
  );
}
