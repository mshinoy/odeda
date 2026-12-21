import { useState, type FormEvent, type ReactNode } from "react";
import {
  useCreateServiceItem,
  useServiceDone,
  useServiceLog,
  useUpdateServiceItem,
  type ServiceItem,
} from "@/api/queries/useService";
import { NativeSelect } from "@/components/NativeSelect";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  PART_CHOICES,
  daysOfField,
  distanceUnit,
  fieldOfMetres,
  metresOfField,
} from "@/features/gear/service/serviceView";

interface DialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

const today = () => new Date().toLocaleDateString("sv-SE");

function Field({
  label,
  htmlFor,
  children,
}: {
  label: string;
  htmlFor: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label htmlFor={htmlFor}>{label}</Label>
      {children}
    </div>
  );
}

/** A blank box is no cost, not a zero. */
function numberOf(text: string): number | null {
  const value = Number(text.trim());
  return text.trim() !== "" && Number.isFinite(value) && value >= 0 ? value : null;
}

/** Marks an item done: the count restarts from that day's odometer. */
export function DoneDialog({ item, open, onOpenChange }: DialogProps & { item: ServiceItem }) {
  const done = useServiceDone(item.item_id);
  const [date, setDate] = useState(today());
  const [cost, setCost] = useState("");
  const [note, setNote] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    done.mutate(
      { done_on: date, cost: numberOf(cost), note: note.trim() || null },
      { onSuccess: () => onOpenChange(false) },
    );
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{item.name}: done</DialogTitle>
          <DialogDescription>
            Counting restarts from the bike&apos;s odometer on that day, so a date in the past
            works.
          </DialogDescription>
        </DialogHeader>
        <form id="service-done" onSubmit={submit} className="grid grid-cols-2 gap-3">
          <Field label="Date" htmlFor="done-date">
            <Input
              id="done-date"
              type="date"
              max={today()}
              value={date}
              onChange={(e) => setDate(e.target.value)}
            />
          </Field>
          <Field label="Cost (optional)" htmlFor="done-cost">
            <Input
              id="done-cost"
              inputMode="decimal"
              value={cost}
              onChange={(e) => setCost(e.target.value)}
            />
          </Field>
          <div className="col-span-2">
            <Field label="Note" htmlFor="done-note">
              <Input id="done-note" value={note} onChange={(e) => setNote(e.target.value)} />
            </Field>
          </div>
        </form>
        {done.error && <p className="text-delta-bad text-sm">{done.error.message}</p>}
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="submit" form="service-done" disabled={done.isPending || !date}>
            Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Add or edit one item: its rule (km and/or days) and, for a chain, the wear limits. */
export function ItemDialog({
  gearId,
  item,
  open,
  onOpenChange,
  onDelete,
}: DialogProps & {
  gearId: number;
  item: ServiceItem | null;
  onDelete?: (itemId: number) => void;
}) {
  const create = useCreateServiceItem(gearId);
  const update = useUpdateServiceItem(item?.item_id ?? 0);
  const save = item ? update : create;
  const [name, setName] = useState(item?.name ?? "");
  const [part, setPart] = useState(item?.part ?? "other");
  const [action, setAction] = useState<ServiceItem["action"]>(item?.action ?? "service");
  const [km, setKm] = useState(fieldOfMetres(item?.interval_m ?? null));
  const [days, setDays] = useState(item?.interval_days ? String(item.interval_days) : "");
  const [warn, setWarn] = useState(item?.wear_warn ? String(item.wear_warn) : "");
  const [limit, setLimit] = useState(item?.wear_limit ? String(item.wear_limit) : "");
  const [notes, setNotes] = useState(item?.notes ?? "");
  const [active, setActive] = useState(item ? item.active === 1 : true);
  const [confirming, setConfirming] = useState(false);

  const intervalM = metresOfField(km);
  const intervalDays = daysOfField(days);
  const valid = name.trim() !== "" && (intervalM !== null || intervalDays !== null);

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate(
      {
        name: name.trim(),
        part,
        action,
        interval_m: intervalM,
        interval_days: intervalDays,
        wear_warn: numberOf(warn) || null,
        wear_limit: numberOf(limit) || null,
        notes: notes.trim() || null,
        active,
      },
      { onSuccess: () => onOpenChange(false) },
    );
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{item ? item.name : "Add a service item"}</DialogTitle>
          <DialogDescription>
            Due by whichever comes first, the distance or the days. Give one or both.
          </DialogDescription>
        </DialogHeader>
        <form id="service-item" onSubmit={submit} className="grid grid-cols-2 gap-3">
          <Field label="Name" htmlFor="item-name">
            <Input id="item-name" value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label="Part" htmlFor="item-part">
            <NativeSelect
              id="item-part"
              className="w-full"
              value={part}
              onChange={(e) => setPart(e.target.value)}
            >
              {PART_CHOICES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
              {!PART_CHOICES.some(([value]) => value === part) && (
                <option value={part}>{part}</option>
              )}
            </NativeSelect>
          </Field>
          <Field label={`Every (${distanceUnit()})`} htmlFor="item-km">
            <Input
              id="item-km"
              inputMode="decimal"
              value={km}
              onChange={(e) => setKm(e.target.value)}
            />
          </Field>
          <Field label="Or every (days)" htmlFor="item-days">
            <Input
              id="item-days"
              inputMode="numeric"
              value={days}
              onChange={(e) => setDays(e.target.value)}
            />
          </Field>
          <Field label="Kind of job" htmlFor="item-action">
            <NativeSelect
              id="item-action"
              className="w-full"
              value={action}
              onChange={(e) => setAction(e.target.value as ServiceItem["action"])}
            >
              <option value="service">Service (clean, lube)</option>
              <option value="replace">Replace</option>
              <option value="check">Check</option>
            </NativeSelect>
          </Field>
          <Field label="Notes" htmlFor="item-notes">
            <Input id="item-notes" value={notes} onChange={(e) => setNotes(e.target.value)} />
          </Field>
          <Field label="Warn at wear (%)" htmlFor="item-warn">
            <Input
              id="item-warn"
              inputMode="decimal"
              value={warn}
              placeholder="chain: 0.5"
              onChange={(e) => setWarn(e.target.value)}
            />
          </Field>
          <Field label="Replace at wear (%)" htmlFor="item-limit">
            <Input
              id="item-limit"
              inputMode="decimal"
              value={limit}
              placeholder="chain: 0.75"
              onChange={(e) => setLimit(e.target.value)}
            />
          </Field>
          <label className="col-span-2 flex items-center gap-2 text-sm">
            <Switch checked={active} onCheckedChange={setActive} />
            Active: an inactive item is kept but never warns
          </label>
        </form>
        {save.error && <p className="text-delta-bad text-sm">{save.error.message}</p>}
        {confirming ? (
          <DialogFooter>
            <p className="text-muted-foreground mr-auto text-sm">
              Delete it? Its log entries stay.
            </p>
            <Button variant="ghost" onClick={() => setConfirming(false)}>
              Cancel
            </Button>
            <Button variant="outline" onClick={() => item && onDelete?.(item.item_id)}>
              Delete
            </Button>
          </DialogFooter>
        ) : (
          <DialogFooter>
            {item && onDelete && (
              <Button variant="ghost" className="mr-auto" onClick={() => setConfirming(true)}>
                Delete
              </Button>
            )}
            <Button variant="ghost" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" form="service-item" disabled={save.isPending || !valid}>
              Save
            </Button>
          </DialogFooter>
        )}
      </DialogContent>
    </Dialog>
  );
}

/** A free entry (a spoke replaced), or a reading: chain wear, which also ticks off its check. */
export function LogDialog({ gearId, open, onOpenChange }: DialogProps & { gearId: number }) {
  const log = useServiceLog(gearId);
  const [kind, setKind] = useState<"note" | "measurement">("measurement");
  const [part, setPart] = useState("chain");
  const [name, setName] = useState("");
  const [date, setDate] = useState(today());
  const [value, setValue] = useState("");
  const [cost, setCost] = useState("");
  const [note, setNote] = useState("");

  const reading = numberOf(value);
  const valid = kind === "measurement" ? reading !== null : name.trim() !== "";

  function submit(event: FormEvent) {
    event.preventDefault();
    log.mutate(
      {
        kind,
        part,
        name: kind === "note" ? name.trim() : null,
        done_on: date,
        value: kind === "measurement" ? reading : null,
        cost: numberOf(cost),
        note: note.trim() || null,
      },
      { onSuccess: () => onOpenChange(false) },
    );
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Log a service or reading</DialogTitle>
          <DialogDescription>
            A reading is a measurement such as chain wear in %. A job is anything else that was
            done, a spoke replaced for example. Neither restarts an item&apos;s count; use Done on
            the item for that.
          </DialogDescription>
        </DialogHeader>
        <form id="service-log" onSubmit={submit} className="grid grid-cols-2 gap-3">
          <Field label="What" htmlFor="log-kind">
            <NativeSelect
              id="log-kind"
              className="w-full"
              value={kind}
              onChange={(e) => setKind(e.target.value as "note" | "measurement")}
            >
              <option value="measurement">A reading (chain wear)</option>
              <option value="note">A job that was done</option>
            </NativeSelect>
          </Field>
          <Field label="Part" htmlFor="log-part">
            <NativeSelect
              id="log-part"
              className="w-full"
              value={part}
              onChange={(e) => setPart(e.target.value)}
            >
              {PART_CHOICES.map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
            </NativeSelect>
          </Field>
          {kind === "measurement" ? (
            <Field label="Wear reading (%)" htmlFor="log-value">
              <Input
                id="log-value"
                inputMode="decimal"
                placeholder="0.4"
                value={value}
                onChange={(e) => setValue(e.target.value)}
              />
            </Field>
          ) : (
            <Field label="What was done" htmlFor="log-name">
              <Input
                id="log-name"
                placeholder="Replaced a rear spoke"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </Field>
          )}
          <Field label="Date" htmlFor="log-date">
            <Input
              id="log-date"
              type="date"
              max={today()}
              value={date}
              onChange={(e) => setDate(e.target.value)}
            />
          </Field>
          <Field label="Cost (optional)" htmlFor="log-cost">
            <Input
              id="log-cost"
              inputMode="decimal"
              value={cost}
              onChange={(e) => setCost(e.target.value)}
            />
          </Field>
          <Field label="Note" htmlFor="log-note">
            <Input id="log-note" value={note} onChange={(e) => setNote(e.target.value)} />
          </Field>
        </form>
        {log.error && <p className="text-delta-bad text-sm">{log.error.message}</p>}
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="submit" form="service-log" disabled={log.isPending || !valid || !date}>
            Save
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
