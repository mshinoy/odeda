// The only place numbers become strings. Inputs are base units as the API sends them:
// metres, seconds, metres per second, degrees Celsius. Missing or non-numeric values render
// as MISSING. The unit system (metric or imperial) is read from here, so a value is converted
// once, at the last step, and never round-trips back through the display unit.
import type { ActivityKind } from "@/lib/activityKind";
import unitsTable from "./unitsTable.json";

export const MISSING = "–";

type MaybeNumber = number | null | undefined;

// Pinned locale: the app is English regardless of the machine it runs on.
const LOCALE = "en-US";

const integer = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
const oneDecimal = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
const fixedDigitsCache = new Map<number, Intl.NumberFormat>();

function fixedDigits(digits: number): Intl.NumberFormat {
  let formatter = fixedDigitsCache.get(digits);
  if (!formatter) {
    formatter = new Intl.NumberFormat(LOCALE, {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    });
    fixedDigitsCache.set(digits, formatter);
  }
  return formatter;
}

// ---------------------------------------------------------------- unit system

export type UnitSystem = "metric" | "imperial";

/** Every measure that can be shown in a unit of the person's choice. */
export const MEASURES = [
  "distance",
  "pace",
  "speed",
  "wind",
  "temperature",
  "elevation",
  "rain",
  "weight",
] as const;
export type Measure = (typeof MEASURES)[number];
/** One unit key per measure ("km", "min/mi", "F", "lb"). */
export type UnitChoices = Record<Measure, string>;

interface UnitSpec {
  kind: "linear" | "pace" | "affine";
  base_per_unit?: number;
  metres?: number;
  scale?: number;
  offset?: number;
  label: string;
  name: string;
  word: string;
}
interface MeasureSpec {
  base: string;
  units: Record<string, UnitSpec>;
  presets: Record<UnitSystem, string>;
}

/**
 * The table of units and exact factors (`unitsTable.json`, shared with `odeda/units.py`; a
 * test on each side fails if they drift). Stored values are metres, seconds (pace: seconds
 * per km), m/s, degrees Celsius, millimetres and kilograms.
 */
export const UNIT_TABLE = unitsTable.measures as unknown as Record<Measure, MeasureSpec>;

/** The table entry for a unit. An unknown unit is a bug, never converted by guess. */
function unitSpec(measure: Measure, unit: string): UnitSpec {
  const found = UNIT_TABLE[measure].units[unit];
  if (!found) throw new Error(`unknown ${measure} unit: ${unit}`);
  return found;
}

/** 1 international mile, exactly. */
export const METRES_PER_MILE = unitSpec("distance", "mi").base_per_unit as number;
/** 1 international foot, exactly. */
export const METRES_PER_FOOT = unitSpec("elevation", "ft").base_per_unit as number;
const KMH_PER_MPS = 3.6;

/** The units a Metric or Imperial preset stands for. */
export function presetChoices(preset: UnitSystem): UnitChoices {
  return Object.fromEntries(MEASURES.map((m) => [m, UNIT_TABLE[m].presets[preset]])) as UnitChoices;
}

/**
 * A saved set of choices made safe: a measure that is missing or names a unit not in the
 * table falls back to the preset's, never to a guess.
 */
export function normalizeChoices(
  raw: Partial<Record<string, unknown>> | null | undefined,
  preset: UnitSystem = "metric",
): UnitChoices {
  const base = presetChoices(preset);
  for (const m of MEASURES) {
    const unit = raw?.[m];
    if (typeof unit === "string" && Object.hasOwn(UNIT_TABLE[m].units, unit)) base[m] = unit;
  }
  return base;
}

/** "metric" or "imperial" when the choices are exactly that preset, otherwise null (custom). */
export function presetOf(choices: UnitChoices): UnitSystem | null {
  for (const preset of ["metric", "imperial"] as const) {
    const want = presetChoices(preset);
    if (MEASURES.every((m) => choices[m] === want[m])) return preset;
  }
  return null;
}

let choices: UnitChoices = presetChoices("metric");

/** Set once at startup from the saved choice, and again when it changes. */
export function setUnitChoices(next: UnitChoices): void {
  choices = next;
}

export function getUnitChoices(): UnitChoices {
  return choices;
}

/** Puts a whole preset in force. */
export function setUnitSystem(next: UnitSystem): void {
  choices = presetChoices(next);
}

/** The preset the current choices equal, or "metric" when they are a mix. */
export function getUnitSystem(): UnitSystem {
  return presetOf(choices) ?? "metric";
}

function spec(measure: Measure): UnitSpec {
  return unitSpec(measure, choices[measure]);
}

/** A stored value in a given unit of its measure. `delta` treats it as a difference. */
export function convertValue(measure: Measure, unit: string, base: number, delta = false): number {
  const u = unitSpec(measure, unit);
  if (u.kind === "pace") return (base * (u.metres as number)) / 1000;
  if (u.kind === "affine") return base * (u.scale as number) + (delta ? 0 : (u.offset as number));
  return base / (u.base_per_unit as number);
}

/** The inverse of `convertValue`: what was typed in a unit, as the stored value. */
export function toStored(measure: Measure, unit: string, value: number): number {
  const u = unitSpec(measure, unit);
  if (u.kind === "pace") return (value * 1000) / (u.metres as number);
  if (u.kind === "affine") return (value - (u.offset as number)) / (u.scale as number);
  return value * (u.base_per_unit as number);
}

/** What is printed after a number of this measure in the unit now chosen: "km", "/mi", "°F". */
export function unitLabel(measure: Measure): string {
  return spec(measure).label;
}

const inUnit = (measure: Measure, base: number, delta = false) =>
  convertValue(measure, choices[measure], base, delta);

/** "km" or "mi": the unit `distanceValue` is in. */
export function distanceUnit(): string {
  return unitLabel("distance");
}

/** Metres as a number of kilometres or miles, unrounded, for chart axes and labels. */
export function distanceValue(metres: number): number {
  return inUnit("distance", metres);
}

/** What someone typed in a distance box (km or miles, whichever is on) as metres. */
export function distanceToMetres(value: number): number {
  return toStored("distance", choices.distance, value);
}

/** Metres as the text of a distance box in the unit on screen: 10000 is "10", or "6.214" in miles. */
export function distanceFieldValue(metres: number): string {
  return String(roundTo(distanceValue(metres), 3));
}

/** A distance the API gives in kilometres, as a number of the display unit, unrounded. */
export function kmValue(km: number): number {
  return distanceValue(km * 1000);
}

/** "/km" or "/mi". */
export function paceUnit(): string {
  return unitLabel("pace");
}

/** Seconds per km as seconds per km or per mile, whichever is on: 300 s/km is 483 s/mile. */
export function paceValue(secondsPerKm: number): number {
  return inUnit("pace", secondsPerKm);
}

/** "km/h", "mph", "m/s" or "kn". */
export function speedUnit(): string {
  return unitLabel("speed");
}

/** A speed in km/h as the speed unit on screen, unrounded. */
export function speedValue(kmh: number): number {
  return inUnit("speed", kmh / KMH_PER_MPS);
}

/** A speed in m/s as the speed unit on screen, unrounded. */
export function speedFromMps(mps: number): number {
  return inUnit("speed", mps);
}

/** "km/h", "mph", "m/s" or "kn" for a wind. */
export function windUnit(): string {
  return unitLabel("wind");
}

/** A wind speed stored in km/h (weather is kept in km/h) as the wind unit on screen, unrounded. */
export function windValue(kmh: number): number {
  return inUnit("wind", kmh / KMH_PER_MPS);
}

/** "m" or "ft". */
export function elevationUnit(): string {
  return unitLabel("elevation");
}

/** Metres of height as metres or feet, unrounded. */
export function elevationValue(metres: number): number {
  return inUnit("elevation", metres);
}

/** "°C" or "°F". */
export function temperatureUnit(): string {
  return unitLabel("temperature");
}

/** A temperature *difference* in Celsius degrees as display degrees: 10 °C apart is 18 °F apart. */
export function temperatureDelta(celsiusDegrees: number): number {
  return inUnit("temperature", celsiusDegrees, true);
}

/** Degrees Celsius as Celsius or Fahrenheit, unrounded. */
export function temperatureValue(celsius: number): number {
  return inUnit("temperature", celsius);
}

/** "mm" or "in". */
export function rainUnit(): string {
  return unitLabel("rain");
}

/** Millimetres of rain as the unit on screen, unrounded. */
export function rainValue(mm: number): number {
  return inUnit("rain", mm);
}

/** "kg", "lb" or "st". */
export function weightUnit(): string {
  return unitLabel("weight");
}

/** Kilograms as the weight unit on screen, unrounded. A *change* converts the same way. */
export function weightValue(kg: number): number {
  return inUnit("weight", kg);
}

function isNumber(value: MaybeNumber): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function roundTo(value: number, digits: number): number {
  const factor = 10 ** digits;
  return Math.round(value * factor) / factor;
}

// ---------------------------------------------------------------- distance, time

export function formatDistance(metres: MaybeNumber): string {
  if (!isNumber(metres)) return MISSING;
  if (distanceUnit() === "mi") return formatMiles(metres);
  // Decide the unit on the rounded value, so 999.6 m becomes "1.0 km", not "1,000 m".
  if (Math.abs(Math.round(metres)) < 1000) return `${integer.format(metres)} m`;

  const km = roundTo(metres / 1000, 1);
  return Math.abs(km) >= 100 ? `${integer.format(km)} km` : `${oneDecimal.format(km)} km`;
}

/** Imperial distance: "0.25 mi" under a mile, "6.2 mi", "104 mi"; a few feet below 0.05 mi. */
function formatMiles(metres: number): string {
  const miles = metres / METRES_PER_MILE;
  if (Math.abs(miles) < 0.05) return `${integer.format(elevationValue(metres))} ${elevationUnit()}`;
  if (Math.abs(miles) < 1) return `${fixedDigits(2).format(roundTo(miles, 2))} mi`;
  const rounded = roundTo(miles, 1);
  return Math.abs(rounded) >= 100
    ? `${integer.format(rounded)} mi`
    : `${oneDecimal.format(rounded)} mi`;
}

/** A distance the API gives in kilometres, always in the big unit: "12.3 km", "7.6 mi". */
export function formatKm(km: MaybeNumber, digits = 1): string {
  if (!isNumber(km)) return MISSING;
  return `${fixedDigits(digits).format(kmValue(km))} ${distanceUnit()}`;
}

/** The same without the unit, for "12.3 of 20.0 km" where the unit is said once. */
export function formatKmBare(km: MaybeNumber, digits = 1): string {
  if (!isNumber(km)) return MISSING;
  return fixedDigits(digits).format(kmValue(km));
}

/** "46:10" under an hour, "1:02:05" from an hour up. */
export function formatDuration(seconds: MaybeNumber): string {
  if (!isNumber(seconds)) return MISSING;
  const sign = seconds < 0 ? "-" : "";
  const total = Math.round(Math.abs(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;

  if (hours === 0) return `${sign}${minutes}:${pad2(secs)}`;
  return `${sign}${hours}:${pad2(minutes)}:${pad2(secs)}`;
}

function pad2(value: number): string {
  return String(value).padStart(2, "0");
}

/**
 * A span too long for a clock, as whole hours: "409 h". Four hundred hours of training
 * reads as "409:06:15" through `formatDuration`, which is a stopwatch, not a total.
 */
export function formatHours(seconds: MaybeNumber): string {
  if (!isNumber(seconds)) return MISSING;
  return `${integer.format(seconds / 3600)} h`;
}

/** m:ss, rounded to the whole second first so 359.6 s is "6:00", never "5:60". */
function minutesSeconds(seconds: number): string {
  const total = Math.round(seconds);
  return `${Math.floor(total / 60)}:${pad2(total % 60)}`;
}

// ---------------------------------------------------------------- pace, speed

// Below these speeds the athlete is standing still (or floating), and pace is meaningless.
const MIN_MOVING_SPEED_MPS = 0.5;
// Slow drills in the pool run well under 0.5 m/s, so swimming gets a lower floor.
const MIN_SWIMMING_SPEED_MPS = 0.2;

export function formatPace(secondsPerKm: MaybeNumber): string {
  if (!isNumber(secondsPerKm) || secondsPerKm <= 0) return MISSING;
  return `${minutesSeconds(paceValue(secondsPerKm))} ${paceUnit()}`;
}

/**
 * A pace's m:ss without its unit, for axis ticks that carry the unit once: "5:12". Takes
 * seconds per km and converts like `formatPace` (300 s/km is "8:03" on imperial).
 */
export function formatPaceBare(secondsPerKm: MaybeNumber): string {
  if (!isNumber(secondsPerKm) || secondsPerKm <= 0) return MISSING;
  return minutesSeconds(paceValue(secondsPerKm));
}

/**
 * m:ss of any number of seconds, never converted: a split's time, a run or walk length, or
 * a pace that is already in the display unit (a chart plotted with `paceValue`). Use
 * `formatPaceBare` for a pace in seconds per km.
 */
export function formatMinSec(seconds: MaybeNumber): string {
  if (!isNumber(seconds) || seconds <= 0) return MISSING;
  return minutesSeconds(seconds);
}

/** The speed itself while moving, or null when too slow to count as moving. */
export function movingSpeed(mps: MaybeNumber): number | null {
  if (!isNumber(mps) || mps <= MIN_MOVING_SPEED_MPS) return null;
  return mps;
}

/** Seconds per km, or null when too slow to count as moving. */
export function paceFromSpeed(mps: MaybeNumber): number | null {
  const moving = movingSpeed(mps);
  return moving === null ? null : 1000 / moving;
}

export function formatSpeed(mps: MaybeNumber, digits = 1): string {
  if (!isNumber(mps)) return MISSING;
  return formatKmh(mps * 3.6, digits);
}

/** A speed already in km/h, for an axis that plots it directly: "19.3 km/h". */
export function formatKmh(kmh: MaybeNumber, digits = 1): string {
  if (!isNumber(kmh)) return MISSING;
  return `${fixedDigits(digits).format(speedValue(kmh))} ${speedUnit()}`;
}

/** A speed already in the display unit (`speedValue`), with its unit: "12.0 mph" or "19.3 km/h". */
export function formatSpeedValue(value: MaybeNumber, digits = 1): string {
  if (!isNumber(value)) return MISSING;
  return `${fixedDigits(digits).format(value)} ${speedUnit()}`;
}

/** A speed already in the display unit, without it, for axis ticks: "12.0". */
export function formatSpeedValueBare(value: MaybeNumber, digits = 1): string {
  if (!isNumber(value)) return MISSING;
  return fixedDigits(digits).format(value);
}

/** A km/h value with no unit, for axis ticks that carry the unit once: "19.3". */
export function formatKmhBare(kmh: MaybeNumber, digits = 1): string {
  if (!isNumber(kmh)) return MISSING;
  return fixedDigits(digits).format(speedValue(kmh));
}

/** A wind speed stored in km/h, in the wind unit chosen: "19 km/h", "12 mph", "5 m/s", "10 kn". */
export function formatWind(kmh: MaybeNumber, digits = 0): string {
  if (!isNumber(kmh)) return MISSING;
  return `${fixedDigits(digits).format(windValue(kmh))} ${windUnit()}`;
}

export function formatSwimPace(mps: MaybeNumber): string {
  if (!isNumber(mps) || mps <= MIN_SWIMMING_SPEED_MPS) return MISSING;
  return formatPer100m(100 / mps);
}

/** Seconds per 100 m, the unit a pool thinks in: "1:42 /100m". */
export function formatPer100m(secondsPer100m: MaybeNumber): string {
  if (!isNumber(secondsPer100m) || secondsPer100m <= 0) return MISSING;
  return `${minutesSeconds(secondsPer100m)} /100m`;
}

/** Speed in the unit each sport thinks in: pace on foot, km/h on a bike, /100m in water. */
export function formatSportSpeed(mps: MaybeNumber, kind: ActivityKind): string {
  switch (kind) {
    case "run":
    case "walk":
      return formatPace(paceFromSpeed(mps));
    case "swim":
      return formatSwimPace(mps);
    case "ride":
    case "strength":
    case "other":
      return formatSpeed(mps);
  }
}

// ---------------------------------------------------------------- body, terrain, ratios

/**
 * A temperature band given by its Celsius edges: "under 20 °C", "20 to 26 °C", "32 °C and
 * over", or the same in °F.
 */
export function formatTemperatureBand(lo: MaybeNumber, hi: MaybeNumber): string {
  const unit = temperatureUnit();
  const edge = (celsius: number) => String(Math.round(temperatureValue(celsius)));
  if (!isNumber(lo) && isNumber(hi)) return `under ${edge(hi)} ${unit}`;
  if (isNumber(lo) && !isNumber(hi)) return `${edge(lo)} ${unit} and over`;
  if (isNumber(lo) && isNumber(hi)) return `${edge(lo)} to ${edge(hi)} ${unit}`;
  return MISSING;
}

/** Stride length given in centimetres: "1.12 m", or "3.7 ft" when height is in feet. */
export function formatStride(cm: MaybeNumber): string {
  if (!isNumber(cm)) return MISSING;
  const metres = cm / 100;
  return elevationUnit() === "ft"
    ? `${oneDecimal.format(elevationValue(metres))} ft`
    : `${fixedDigits(2).format(metres)} m`;
}

/** Rain or snow depth in millimetres, as "1.4 mm" or "0.06 in". */
export function formatPrecipitation(mm: MaybeNumber): string {
  if (!isNumber(mm)) return MISSING;
  return rainUnit() === "in"
    ? `${fixedDigits(2).format(rainValue(mm))} in`
    : `${oneDecimal.format(mm)} mm`;
}

/** "22°C", or "72°F" on imperial. Takes degrees Celsius. */
export function formatTemperature(celsius: MaybeNumber): string {
  if (!isNumber(celsius)) return MISSING;
  return `${Math.round(temperatureValue(celsius))}${temperatureUnit()}`;
}

/** A unitless count or score, rounded: "139", "1,145". */
export function formatInteger(value: MaybeNumber): string {
  if (!isNumber(value)) return MISSING;
  return integer.format(value);
}

export function formatHeartRate(bpm: MaybeNumber): string {
  if (!isNumber(bpm)) return MISSING;
  return `${integer.format(bpm)} bpm`;
}

export function formatElevation(metres: MaybeNumber): string {
  if (!isNumber(metres)) return MISSING;
  return `${integer.format(elevationValue(metres))} ${elevationUnit()}`;
}

/** Takes a value already in percent, as the API sends `*_pct` fields: 12.5 → "12.5%". */
export function formatPercent(pct: MaybeNumber, digits = 0): string {
  if (!isNumber(pct)) return MISSING;
  return `${fixedDigits(digits).format(pct)}%`;
}

/** Direction and size of a change in percent: "▲ 4%", "▼ 3%", "0%". Whether it is good is not decided here. */
export function formatDelta(pct: MaybeNumber, digits = 0): string {
  if (!isNumber(pct)) return MISSING;
  const rounded = roundTo(pct, digits);
  // Also catches -0 and values that round to zero, which should not carry an arrow.
  if (rounded === 0) return `${fixedDigits(digits).format(0)}%`;

  const arrow = rounded > 0 ? "▲" : "▼";
  return `${arrow} ${fixedDigits(digits).format(Math.abs(rounded))}%`;
}

// ---------------------------------------------------------------- dates

// All date formatters run in UTC over a "wall clock" Date (see parseWallClock), so a
// YYYY-MM-DD day or an activity's local start time never shifts with the viewer's zone.
const dateFormat = new Intl.DateTimeFormat(LOCALE, {
  timeZone: "UTC",
  month: "short",
  day: "numeric",
});
const dateYearFormat = new Intl.DateTimeFormat(LOCALE, {
  timeZone: "UTC",
  month: "short",
  day: "numeric",
  year: "numeric",
});
const timeFormat = new Intl.DateTimeFormat(LOCALE, {
  timeZone: "UTC",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});
const weekdayFormat = new Intl.DateTimeFormat(LOCALE, { timeZone: "UTC", weekday: "short" });
const longDateFormat = new Intl.DateTimeFormat(LOCALE, {
  timeZone: "UTC",
  weekday: "long",
  month: "long",
  day: "numeric",
});
const monthYearFormat = new Intl.DateTimeFormat(LOCALE, {
  timeZone: "UTC",
  month: "short",
  year: "numeric",
});

const WALL_CLOCK = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?)?$/;

/**
 * A Date whose UTC fields hold the wall-clock time to display.
 * "2026-09-22" and "2026-09-22T07:15:00" (no offset: the API's local times) are taken as
 * written. Strings with Z or an offset are real instants, shown in the viewer's zone.
 */
function parseWallClock(iso: string): Date | null {
  const match = WALL_CLOCK.exec(iso.trim());
  if (match) {
    const [, y, mo, d, h, mi, s] = match;
    const date = new Date(
      Date.UTC(
        Number(y),
        Number(mo) - 1,
        Number(d),
        Number(h ?? 0),
        Number(mi ?? 0),
        Number(s ?? 0),
      ),
    );
    // Date.UTC rolls "2026-02-30" over into March; reject it instead.
    const valid = date.getUTCMonth() === Number(mo) - 1 && date.getUTCDate() === Number(d);
    return valid ? date : null;
  }

  const instant = new Date(iso);
  if (Number.isNaN(instant.getTime())) return null;
  return new Date(
    Date.UTC(
      instant.getFullYear(),
      instant.getMonth(),
      instant.getDate(),
      instant.getHours(),
      instant.getMinutes(),
      instant.getSeconds(),
    ),
  );
}

function dayLabel(date: Date, today: Date): string {
  const sameYear = date.getUTCFullYear() === today.getFullYear();
  return (sameYear ? dateFormat : dateYearFormat).format(date);
}

/** "Sep 22", or "Sep 22, 2025" outside the current year. */
export function formatDate(iso: string | null | undefined, today: Date = new Date()): string {
  const date = iso ? parseWallClock(iso) : null;
  if (!date) return MISSING;
  return dayLabel(date, today);
}

/** "Sep 22, 07:15", or "Sep 22, 2025, 07:15" outside the current year. */
export function formatDateTime(iso: string | null | undefined, today: Date = new Date()): string {
  const date = iso ? parseWallClock(iso) : null;
  if (!date) return MISSING;
  return `${dayLabel(date, today)}, ${timeFormat.format(date)}`;
}

/**
 * A `YYYY-MM` period: "Sep 2025". The year is always there, unlike `formatDate`'s
 * rule — a month axis spans years, and a bare "Sep" on one has nothing to place it.
 */
export function formatMonth(period: string | null | undefined): string {
  const date = period ? parseWallClock(`${period}-01`) : null;
  if (!date) return MISSING;
  return monthYearFormat.format(date);
}

/** "Tue". */
export function formatWeekday(iso: string | null | undefined): string {
  const date = iso ? parseWallClock(iso) : null;
  if (!date) return MISSING;
  return weekdayFormat.format(date);
}

/** "17 s", or "1 min 10 s" from a minute up: a small amount of time, said as one. */
export function formatShortSeconds(seconds: MaybeNumber): string {
  if (!isNumber(seconds)) return MISSING;
  const total = Math.round(Math.abs(seconds));
  if (total < 60) return `${total} s`;
  const minutes = Math.floor(total / 60);
  const rest = total % 60;
  return rest === 0 ? `${minutes} min` : `${minutes} min ${rest} s`;
}

/** "Monday, November 9": the day a page is about, spelled out. */
export function formatLongDate(iso: string | null | undefined): string {
  const date = iso ? parseWallClock(iso) : null;
  if (!date) return MISSING;
  return longDateFormat.format(date);
}

// ---------------------------------------------------------------- plain numbers

/** "86.1" — a unitless value with fixed decimals. */
export function formatDecimal(value: MaybeNumber, digits = 1): string {
  if (!isNumber(value)) return MISSING;
  return fixedDigits(digits).format(value);
}

/** "48 ms", "7.7 h", or the number alone when the metric carries no unit: "72". */
export function formatWithUnit(value: MaybeNumber, unit: string, digits = 0): string {
  if (!isNumber(value)) return MISSING;
  const number = fixedDigits(digits).format(value);
  return unit === "" ? number : `${number} ${unit}`;
}

/** "+3.2" / "−4.9" (a true minus sign), for values whose sign is the point, like form. */
export function formatSigned(value: MaybeNumber, digits = 1): string {
  if (!isNumber(value)) return MISSING;
  const rounded = roundTo(value, digits);
  if (rounded === 0) return fixedDigits(digits).format(0);
  const sign = rounded > 0 ? "+" : "−";
  return `${sign}${fixedDigits(digits).format(Math.abs(rounded))}`;
}

/** How many decimals a lab wrote a result with: "4.25" has two, "1,200" none. */
export function writtenDecimals(text: string): number {
  return /\.(\d+)$/.exec(text.trim())?.[1]?.length ?? 0;
}

/**
 * A percentage whose direction is the point, not its size: aerobic decoupling of
 * 12.46 reads "+12.5%" (the second half cost more beats), -3.1 reads "−3.1%".
 */
export function formatSignedPercent(pct: MaybeNumber, digits = 1): string {
  if (!isNumber(pct)) return MISSING;
  return `${formatSigned(pct, digits)}%`;
}

/** Efficiency factor: metres per minute per beat per minute. "0.89 m/min/bpm". */
export function formatEfficiencyFactor(value: MaybeNumber): string {
  if (!isNumber(value)) return MISSING;
  return `${fixedDigits(2).format(value)} m/min/bpm`;
}

/** Garmin's running VO2max estimate: "46.0 ml/kg/min". */
export function formatVo2max(value: MaybeNumber): string {
  if (!isNumber(value)) return MISSING;
  return `${oneDecimal.format(value)} ml/kg/min`;
}

/**
 * A ratio against a baseline of 1, as the percentage it differs by: 1.12 → "+12%".
 * Used for a route segment's speed against your own average on that route.
 */
export function formatRelative(ratio: MaybeNumber, digits = 0): string {
  if (!isNumber(ratio)) return MISSING;
  return `${formatSigned((ratio - 1) * 100, digits)}%`;
}

// ---------------------------------------------------------------- the gym

/** What an exercise Garmin could not name is called. */
export const UNLABELLED_EXERCISE = "Unlabelled";

/**
 * "BARBELL_DEADLIFT" → "Barbell deadlift". The subcategory names the exercise when
 * Garmin supplies one, because it is the specific one ("Romanian deadlift", not
 * "Deadlift"). `UNKNOWN` and a missing category both read as unlabelled.
 */
export function formatExerciseName(
  category: string | null | undefined,
  subCategory: string | null | undefined = null,
): string {
  const name = subCategory || category;
  if (!name || name === "UNKNOWN") return UNLABELLED_EXERCISE;
  const words = name.trim().toLowerCase().split(/_+/).filter(Boolean).join(" ");
  if (!words) return UNLABELLED_EXERCISE;
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** A weight of kilograms in the weight unit chosen: "72.4 kg", "159.6 lb", "11.4 st". */
export function formatBodyWeight(kg: MaybeNumber, digits = 1): string {
  if (!isNumber(kg)) return MISSING;
  return `${fixedDigits(digits).format(weightValue(kg))} ${weightUnit()}`;
}

/** A weight in kilograms as a bare number of the unit chosen, for tables that carry the unit once. */
export function formatBodyWeightBare(kg: MaybeNumber, digits = 1): string {
  if (!isNumber(kg)) return MISSING;
  return fixedDigits(digits).format(weightValue(kg));
}

/** A change in weight, signed: "+0.4 kg", "-1.0 lb". Takes kilograms. */
export function formatBodyWeightChange(kg: MaybeNumber, digits = 1): string {
  if (!isNumber(kg)) return MISSING;
  const value = weightValue(kg);
  const text = fixedDigits(digits).format(Math.abs(value));
  const sign = Number(text) === 0 ? "" : value > 0 ? "+" : "−";
  return `${sign}${text} ${weightUnit()}`;
}

/** Garmin weighs a lift in grams; shown in the weight unit chosen. "22.5 kg", whole from 100 up. */
export function formatWeight(grams: MaybeNumber): string {
  if (!isNumber(grams)) return MISSING;
  const value = weightValue(grams / 1000);
  return Math.abs(value) >= 100
    ? `${integer.format(value)} ${weightUnit()}`
    : `${oneDecimal.format(value)} ${weightUnit()}`;
}

/** Volume is weight × reps, so it is grams too, and it gets large: "4,850 kg". */
export function formatVolume(grams: MaybeNumber): string {
  if (!isNumber(grams)) return MISSING;
  return `${integer.format(weightValue(grams / 1000))} ${weightUnit()}`;
}

/** "14 sets · 135 reps"; either part is left out when Garmin has no count for it. */
export function formatSetsReps(sets: MaybeNumber, reps: MaybeNumber): string {
  const parts = [countOf(sets, "set", "sets"), countOf(reps, "rep", "reps")].filter(
    (part): part is string => part !== null,
  );
  return parts.length > 0 ? parts.join(" · ") : MISSING;
}

function countOf(value: MaybeNumber, one: string, many: string): string | null {
  if (!isNumber(value)) return null;
  const n = Math.round(value);
  return `${integer.format(n)} ${Math.abs(n) === 1 ? one : many}`;
}

/** Which rows of a list are on screen: "1–50 of 488". */
export function formatCountRange(
  first: MaybeNumber,
  last: MaybeNumber,
  total: MaybeNumber,
): string {
  if (!isNumber(first) || !isNumber(last) || !isNumber(total)) return MISSING;
  return `${integer.format(first)}–${integer.format(last)} of ${integer.format(total)}`;
}

/**
 * A span that is only roughly known: "8 min", "1.4 h", "2.1 days".
 *
 * `formatDuration` is a stopwatch, and "1:22:12" on an estimate claims a precision
 * the number does not have. The unit steps at an hour and at a day.
 */
export function formatRoughDuration(seconds: MaybeNumber): string {
  if (!isNumber(seconds)) return MISSING;
  const minutes = seconds / 60;
  if (minutes < 60) return `${Math.round(minutes)} min`;
  const hours = minutes / 60;
  if (hours < 24) return `${fixedDigits(1).format(hours)} h`;
  return `${fixedDigits(1).format(hours / 24)} days`;
}

/** "1 day" / "115 days". */
export function formatDays(days: MaybeNumber): string {
  if (!isNumber(days)) return MISSING;
  const n = Math.round(days);
  return `${integer.format(n)} ${Math.abs(n) === 1 ? "day" : "days"}`;
}

// ---------------------------------------------------------------- relative time

/**
 * "just now", "12 min ago", "3 h ago", "2 d ago". Server timestamps without an offset are
 * the server's local wall clock, which this app assumes is the viewer's too.
 */
export function formatAgo(iso: string | null | undefined, now: Date = new Date()): string {
  const then = iso ? parseWallClock(iso) : null;
  if (!then) return MISSING;
  const nowWall = Date.UTC(
    now.getFullYear(),
    now.getMonth(),
    now.getDate(),
    now.getHours(),
    now.getMinutes(),
    now.getSeconds(),
  );
  const minutes = Math.floor((nowWall - then.getTime()) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return `${integer.format(Math.floor(hours / 24))} d ago`;
}

/** The other direction: "in 12 min", "in 4 h", "in 2 d", and "now" once it is due. */
export function formatIn(iso: string | null | undefined, now: Date = new Date()): string {
  const then = iso ? parseWallClock(iso) : null;
  if (!then) return MISSING;
  const nowWall = Date.UTC(
    now.getFullYear(),
    now.getMonth(),
    now.getDate(),
    now.getHours(),
    now.getMinutes(),
    now.getSeconds(),
  );
  const minutes = Math.ceil((then.getTime() - nowWall) / 60_000);
  if (minutes < 1) return "now";
  if (minutes < 60) return `in ${minutes} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `in ${hours} h`;
  return `in ${integer.format(Math.round(hours / 24))} d`;
}
