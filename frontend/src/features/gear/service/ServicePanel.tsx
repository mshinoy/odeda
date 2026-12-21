import { useState } from "react";
import type { GearRecord } from "@/api/adapters";
import {
  useApplyServiceTemplate,
  useDeleteServiceItem,
  useDeleteServiceLog,
  useService,
  type ServiceItem,
} from "@/api/queries/useService";
import { EmptyState } from "@/components/EmptyState";
import { SectionCard } from "@/components/SectionCard";
import { StatusDot } from "@/components/StatusDot";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { DoneDialog, ItemDialog, LogDialog } from "@/features/gear/service/ServiceDialogs";
import {
  dueSummary,
  intervalText,
  leftText,
  statusLabel,
  statusTone,
} from "@/features/gear/service/serviceView";
import { formatDate, formatDistance } from "@/lib/format";

/**
 * Maintenance for one gear item: what each part needs, how close it is, and what was
 * done. Progress runs on the item's odometer, so a logged ride moves every bar.
 */
export function ServicePanel({ item }: { item: GearRecord }) {
  const service = useService(item.id);
  const template = useApplyServiceTemplate(item.id);
  const removeItem = useDeleteServiceItem();
  const removeLog = useDeleteServiceLog();
  const [doing, setDoing] = useState<ServiceItem | null>(null);
  const [editing, setEditing] = useState<ServiceItem | "new" | null>(null);
  const [logging, setLogging] = useState(false);
  const [showLog, setShowLog] = useState(false);

  const data = service.data;
  const summary = data ? dueSummary(data.overdue, data.soon) : "";

  return (
    <SectionCard
      title={`${item.name}: maintenance`}
      question="What does it need next, and what has been done?"
      note={data ? `odometer ${formatDistance(data.odometer_m)}` : undefined}
    >
      {service.isPending && <Skeleton className="h-24 w-full rounded-xl" />}
      {service.error && <EmptyState message={service.error.message} />}
      {data && (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="sm" onClick={() => setEditing("new")}>
              Add an item
            </Button>
            <Button variant="outline" size="sm" onClick={() => setLogging(true)}>
              Log a service or reading
            </Button>
            {data.templates.map((name) => (
              <Button
                key={name}
                variant="ghost"
                size="sm"
                disabled={template.isPending}
                onClick={() => template.mutate(name)}
                title="Adds the standard items this bike does not have yet. Counting starts today."
              >
                Add standard {name.replace("_", "-")} items
              </Button>
            ))}
            {summary && (
              <span className="text-muted-foreground ml-auto text-sm font-medium">{summary}</span>
            )}
          </div>
          {template.error && <p className="text-delta-bad text-sm">{template.error.message}</p>}

          {data.items.length === 0 ? (
            <EmptyState message="Nothing is tracked yet. Add the standard items, or one of your own." />
          ) : (
            <ul className="flex flex-col divide-y">
              {data.items.map((row) => (
                <li
                  key={row.item_id}
                  className={`flex flex-wrap items-center gap-x-4 gap-y-1 py-3 ${row.active ? "" : "opacity-50"}`}
                >
                  <div className="flex min-w-48 flex-1 flex-col gap-0.5">
                    <span className="font-medium">{row.name}</span>
                    <span className="text-muted-foreground text-xs">
                      {intervalText(row)} · {row.last_done_logged ? "last done" : "counting from"}{" "}
                      {formatDate(row.last_done_on)} at {formatDistance(row.last_done_odometer_m)}
                    </span>
                    {row.wear_value !== null && (
                      <span className="text-muted-foreground text-xs">
                        wear {row.wear_value}% on {formatDate(row.wear_measured_on)}
                        {row.wear_limit ? ` (replace at ${row.wear_limit}%)` : ""}
                      </span>
                    )}
                  </div>
                  <div className="flex flex-col items-end gap-0.5 text-sm">
                    <StatusDot tone={statusTone[row.status]} label={statusLabel[row.status]} />
                    <span className="text-muted-foreground text-xs tabular-nums">
                      {leftText(row)}
                    </span>
                  </div>
                  <div className="flex gap-1">
                    <Button size="sm" variant="outline" onClick={() => setDoing(row)}>
                      Done
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setEditing(row)}>
                      Edit
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}

          {data.log.length > 0 && (
            <div className="flex flex-col gap-2">
              <button
                type="button"
                className="text-muted-foreground w-fit text-sm underline-offset-4 hover:underline"
                onClick={() => setShowLog((open) => !open)}
              >
                {showLog ? "Hide" : "Show"} the log ({data.log.length})
              </button>
              {showLog && (
                <ul className="flex flex-col divide-y text-sm">
                  {data.log.map((entry) => (
                    <li key={entry.log_id} className="flex flex-wrap items-baseline gap-x-3 py-2">
                      <span className="text-muted-foreground w-28 tabular-nums">
                        {formatDate(entry.done_on)}
                      </span>
                      <span className="font-medium">{entry.name}</span>
                      {entry.value !== null && <span>{entry.value}%</span>}
                      <span className="text-muted-foreground text-xs">
                        at {formatDistance(entry.odometer_m)}
                        {entry.cost !== null ? ` · ${entry.cost}` : ""}
                        {entry.note ? ` · ${entry.note}` : ""}
                      </span>
                      <Button
                        size="sm"
                        variant="ghost"
                        className="ml-auto"
                        disabled={removeLog.isPending}
                        onClick={() => removeLog.mutate(entry.log_id)}
                      >
                        Remove
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
              {removeLog.error && (
                <p className="text-delta-bad text-sm">{removeLog.error.message}</p>
              )}
            </div>
          )}
        </>
      )}

      {doing && (
        <DoneDialog
          key={doing.item_id}
          item={doing}
          open
          onOpenChange={(open) => !open && setDoing(null)}
        />
      )}
      {editing && (
        <ItemDialog
          key={editing === "new" ? "new" : editing.item_id}
          gearId={item.id}
          item={editing === "new" ? null : editing}
          open
          onOpenChange={(open) => !open && setEditing(null)}
          onDelete={
            editing !== "new"
              ? (id) => removeItem.mutate(id, { onSuccess: () => setEditing(null) })
              : undefined
          }
        />
      )}
      {logging && <LogDialog gearId={item.id} open onOpenChange={setLogging} />}
    </SectionCard>
  );
}
