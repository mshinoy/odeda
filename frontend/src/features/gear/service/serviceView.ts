import type { ServiceItem } from "@/api/queries/useService";
import { distanceToMetres, distanceUnit, formatDistance, distanceFieldValue } from "@/lib/format";

type Status = ServiceItem["status"];
export type ServiceTone = "good" | "warning" | "critical";

export const statusTone: Record<Status, ServiceTone> = {
  ok: "good",
  soon: "warning",
  overdue: "critical",
};

export const statusLabel: Record<Status, string> = {
  ok: "OK",
  soon: "Due soon",
  overdue: "Overdue",
};

/** The measure that says how close an item is: "812 km left", "3 days over". */
export function leftText(
  item: Pick<ServiceItem, "km_left" | "days_left" | "status" | "interval_m" | "interval_days">,
): string {
  const parts: string[] = [];
  if (item.km_left !== null) {
    const metres = Math.abs(item.km_left) * 1000;
    parts.push(`${formatDistance(metres)} ${item.km_left < 0 ? "over" : "left"}`);
  }
  if (item.days_left !== null) {
    const days = Math.abs(item.days_left);
    parts.push(`${days} ${days === 1 ? "day" : "days"} ${item.days_left < 0 ? "over" : "left"}`);
  }
  return parts.join(" · ");
}

/** "every 600 km or 90 days", the rule the item follows. */
export function intervalText(item: Pick<ServiceItem, "interval_m" | "interval_days">): string {
  const parts: string[] = [];
  if (item.interval_m) parts.push(formatDistance(item.interval_m));
  if (item.interval_days) parts.push(`${item.interval_days} days`);
  return `every ${parts.join(" or ")}`;
}

/** Metres in a form field's unit, or null for a blank or invalid box. */
export function metresOfField(text: string): number | null {
  const trimmed = text.trim();
  if (trimmed === "") return null;
  const value = Number(trimmed);
  return Number.isFinite(value) && value > 0 ? distanceToMetres(value) : null;
}

export function fieldOfMetres(metres: number | null): string {
  return metres === null ? "" : distanceFieldValue(metres);
}

/** A whole-number day count from a box, or null. */
export function daysOfField(text: string): number | null {
  const value = Number(text.trim());
  return text.trim() !== "" && Number.isInteger(value) && value > 0 ? value : null;
}

export { distanceUnit };

/** The one line the Today card and the page header lead with. */
export function dueSummary(overdue: number, soon: number): string {
  const parts: string[] = [];
  if (overdue) parts.push(`${overdue} overdue`);
  if (soon) parts.push(`${soon} due soon`);
  return parts.join(", ");
}

/** Parts a free log entry can name; a `part` of "chain" with a reading is chain wear. */
export const PART_CHOICES = [
  ["chain", "Chain"],
  ["cassette", "Cassette"],
  ["chainrings", "Chainrings"],
  ["tyres", "Tyres"],
  ["brake_pads", "Brake pads"],
  ["cables", "Cables"],
  ["wheels", "Wheels / spokes"],
  ["drivetrain_clean", "Drivetrain clean"],
  ["other", "Other"],
] as const;
