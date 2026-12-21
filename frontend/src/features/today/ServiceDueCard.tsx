import { Link } from "react-router-dom";
import { useServiceDue } from "@/api/queries/useService";
import { StatusDot } from "@/components/StatusDot";
import { leftText, statusLabel, statusTone } from "@/features/gear/service/serviceView";

/** Bike parts due or close to it. Nothing is drawn when nothing is, or nothing is tracked. */
export function ServiceDueCard() {
  const due = useServiceDue();
  const items = due.data?.items ?? [];
  if (items.length === 0) return null;

  return (
    <section className="bg-card shadow-card flex flex-col gap-3 rounded-2xl border p-5">
      <header className="flex items-baseline justify-between gap-3">
        <h2 className="text-base font-semibold tracking-tight">Maintenance due</h2>
        <Link
          to="/gear"
          className="text-muted-foreground text-sm underline-offset-4 hover:underline"
        >
          Open gear
        </Link>
      </header>
      <ul className="flex flex-col gap-1.5 text-sm">
        {items.slice(0, 5).map((item) => (
          <li key={item.item_id} className="flex flex-wrap items-center gap-x-3">
            <StatusDot tone={statusTone[item.status]} label={statusLabel[item.status]} />
            <span className="font-medium">
              {item.gear_name}: {item.name}
            </span>
            <span className="text-muted-foreground text-xs tabular-nums">{leftText(item)}</span>
          </li>
        ))}
      </ul>
      {items.length > 5 && (
        <p className="text-muted-foreground text-xs">
          and {items.length - 5} more on the Gear page
        </p>
      )}
    </section>
  );
}
