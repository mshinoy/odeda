import { Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import {
  useClearLabTarget,
  useDeleteLabResult,
  useSetLabTarget,
  type LabTest,
} from "@/api/queries/useLabs";
import { NativeSelect } from "@/components/NativeSelect";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LabTrendChart } from "@/features/health/labs/LabTrendChart";
import { valueText } from "@/features/health/labs/labText";
import { formatDate } from "@/lib/format";

function TargetForm({ test }: { test: LabTest }) {
  const save = useSetLabTarget();
  const clear = useClearLabTarget();
  const [kind, setKind] = useState<"max" | "min">(test.target?.kind ?? "max");
  const [value, setValue] = useState(test.target ? String(test.target.value) : "");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const number = Number(value);
    if (value.trim() === "" || !Number.isFinite(number)) return;
    save.mutate({ test: test.test, kind, value: number });
  };

  return (
    <form onSubmit={submit} className="flex flex-wrap items-center gap-2 text-sm">
      <span className="text-muted-foreground">My target</span>
      <NativeSelect
        aria-label="Target direction"
        value={kind}
        onChange={(e) => setKind(e.target.value === "min" ? "min" : "max")}
      >
        <option value="max">under</option>
        <option value="min">over</option>
      </NativeSelect>
      <Input
        aria-label="Target value"
        className="w-24"
        inputMode="decimal"
        value={value}
        onChange={(e) => setValue(e.target.value)}
      />
      <span className="text-muted-foreground">{test.latest.unit}</span>
      <Button type="submit" size="sm" disabled={save.isPending}>
        Save target
      </Button>
      {test.target && (
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => clear.mutate(test.test, { onSuccess: () => setValue("") })}
        >
          Remove
        </Button>
      )}
      {save.error && <span className="text-destructive">{save.error.message}</span>}
    </form>
  );
}

/** What opens under a test's row: its trend, the target and every result, newest first. */
export function LabDetail({ test, readOnly }: { test: LabTest; readOnly: boolean }) {
  const remove = useDeleteLabResult();
  return (
    <div className="flex flex-col gap-4 py-3">
      {test.charted && <LabTrendChart test={test} />}
      {!readOnly && test.charted && <TargetForm test={test} />}
      <ul className="flex flex-col gap-1 text-sm">
        {[...test.results].reverse().map((result) => (
          <li key={result.id} className="flex flex-wrap items-center gap-x-4">
            <span className="w-28">{formatDate(result.day)}</span>
            <span className="font-medium tabular-nums">{valueText(result)}</span>
            {result.reference && (
              <span className="text-muted-foreground text-xs">range {result.reference}</span>
            )}
            {result.source && (
              <span className="text-muted-foreground text-xs break-all">{result.source}</span>
            )}
            {!readOnly && (
              <Button
                size="icon-xs"
                variant="ghost"
                aria-label={`Delete ${test.test} on ${formatDate(result.day)}`}
                onClick={() => {
                  if (window.confirm(`Delete ${test.test} on ${formatDate(result.day)}?`))
                    remove.mutate(result.id);
                }}
              >
                <Trash2 />
              </Button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
