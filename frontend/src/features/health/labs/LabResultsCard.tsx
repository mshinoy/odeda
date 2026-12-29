import { useLabs } from "@/api/queries/useLabs";
import { useConfig } from "@/api/queries/useSettings";
import { SectionCard } from "@/components/SectionCard";
import { LabEntry } from "@/features/health/labs/LabEntry";
import { LabReports } from "@/features/health/labs/LabReports";
import { LabTable } from "@/features/health/labs/LabTable";
import { isEcg } from "@/features/health/labs/labText";

/**
 * Blood tests and the like. Numbers and the lab's own ranges, nothing about what they
 * mean. The page's range toggle does not reach it: results are months apart.
 */
export function LabResultsCard() {
  const labs = useLabs();
  const config = useConfig();
  // Until the server says otherwise, offer no changes: a demo refuses them all.
  const readOnly = config.data?.demo ?? true;

  if (labs.isPending) return null;

  return (
    <SectionCard
      title="Lab results"
      question="What did my last tests say, and how have they moved?"
      note="all dates"
    >
      {labs.error ? (
        <p className="text-destructive text-sm">{labs.error.message}</p>
      ) : (
        <>
          {!readOnly && <LabEntry tests={labs.data.tests} />}
          {labs.data.tests.length === 0 ? (
            <p className="text-muted-foreground text-sm">No results yet.</p>
          ) : (
            <LabTable tests={labs.data.tests.filter((t) => !isEcg(t))} readOnly={readOnly} />
          )}
          {labs.data.tests.some(isEcg) && (
            <details>
              <summary className="cursor-pointer text-base font-medium">ECG readings</summary>
              <LabTable tests={labs.data.tests.filter(isEcg)} readOnly={readOnly} />
            </details>
          )}
          <LabReports reports={labs.data.reports} readOnly={readOnly} />
        </>
      )}
    </SectionCard>
  );
}
