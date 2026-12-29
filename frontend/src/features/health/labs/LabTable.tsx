import { ChevronDown, ChevronRight } from "lucide-react";
import { Fragment, useState } from "react";
import type { LabTest } from "@/api/queries/useLabs";
import { LabDetail } from "@/features/health/labs/LabDetail";
import { changeText, STATUS_LABEL, targetText, valueText } from "@/features/health/labs/labText";
import { formatDate, MISSING } from "@/lib/format";
import { cn } from "@/lib/utils";

/** A phone keeps the name, the latest value, the change and the range verdict. */
const WIDE_ONLY = "hidden sm:table-cell";

const HEADINGS = [
  { label: "Test", className: "" },
  { label: "Latest", className: "" },
  { label: "Previous", className: WIDE_ONLY },
  { label: "Change", className: "" },
  { label: "Lab range", className: WIDE_ONLY },
  { label: "In range?", className: "" },
  { label: "My target", className: WIDE_ONLY },
];

function Status({ status }: { status: LabTest["latest"]["status"] }) {
  if (!status) return <span className="text-muted-foreground">{MISSING}</span>;
  return (
    <span
      className={
        status === "in" ? "text-muted-foreground" : "bg-muted rounded px-1.5 py-0.5 font-medium"
      }
    >
      {STATUS_LABEL[status]}
    </span>
  );
}

function Dated({ result }: { result: LabTest["latest"] }) {
  return (
    <>
      <span className="font-medium tabular-nums">{valueText(result)}</span>
      <span className="text-muted-foreground block text-xs">{formatDate(result.day)}</span>
    </>
  );
}

/** One row a test; a press on its name opens the trend and the history under it. */
export function LabTable({ tests, readOnly }: { tests: LabTest[]; readOnly: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-muted-foreground text-xs">
          <tr>
            {HEADINGS.map(({ label, className }) => (
              <th
                key={label}
                scope="col"
                className={cn("py-2 pr-2 font-normal sm:pr-4", className)}
              >
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {tests.map((test) => {
            const expanded = open === test.test;
            const Chevron = expanded ? ChevronDown : ChevronRight;
            return (
              <Fragment key={test.test}>
                <tr className="border-t align-top">
                  <th scope="row" className="py-2 pr-2 font-medium sm:pr-4">
                    <button
                      type="button"
                      className="flex items-center gap-1 text-left"
                      aria-expanded={expanded}
                      onClick={() => setOpen(expanded ? null : test.test)}
                    >
                      <Chevron className="text-muted-foreground size-4 shrink-0" />
                      {test.test}
                    </button>
                  </th>
                  <td className="py-2 pr-2 sm:pr-4">
                    <Dated result={test.latest} />
                  </td>
                  <td className={cn("py-2 pr-2 sm:pr-4", WIDE_ONLY)}>
                    {test.previous ? <Dated result={test.previous} /> : MISSING}
                  </td>
                  <td className="py-2 pr-2 tabular-nums sm:pr-4">{changeText(test)}</td>
                  <td className={cn("py-2 pr-2 tabular-nums sm:pr-4", WIDE_ONLY)}>
                    {test.latest.reference || MISSING}
                  </td>
                  <td className="py-2 sm:pr-4">
                    <Status status={test.latest.status} />
                  </td>
                  <td className={cn("py-2 whitespace-nowrap", WIDE_ONLY)}>
                    {test.target ? targetText(test.target) : MISSING}
                  </td>
                </tr>
                {expanded && (
                  <tr>
                    <td colSpan={HEADINGS.length}>
                      <LabDetail test={test} readOnly={readOnly} />
                    </td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
