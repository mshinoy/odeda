import { FileText, Trash2 } from "lucide-react";
import { reportUrl, useDeleteLabReport, type LabReport } from "@/api/queries/useLabs";
import { Button } from "@/components/ui/button";
import { formatDate } from "@/lib/format";

export function LabReports({ reports, readOnly }: { reports: LabReport[]; readOnly: boolean }) {
  const remove = useDeleteLabReport();
  if (reports.length === 0) return null;
  return (
    <div className="flex flex-col gap-2">
      <h3 className="text-base font-medium">Reports</h3>
      <ul className="flex flex-col gap-1 text-sm">
        {reports.map((report) => (
          <li key={report.id} className="flex flex-wrap items-center gap-x-4">
            <span className="w-28">{formatDate(report.day)}</span>
            <a
              href={reportUrl(report.id)}
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-1 break-all underline underline-offset-2"
            >
              <FileText className="size-4 shrink-0" />
              {report.filename}
            </a>
            {!readOnly && (
              <Button
                size="icon-xs"
                variant="ghost"
                aria-label={`Delete ${report.filename}`}
                onClick={() => {
                  if (window.confirm(`Delete ${report.filename}?`)) remove.mutate(report.id);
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
