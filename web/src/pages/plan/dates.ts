/** Pure day arithmetic on ISO days (`2026-12-09`), independent of the browser's zone. */
import { formatDay } from "../../lib/format";

const ISO_DAY = /^(\d{4})-(\d{2})-(\d{2})$/;
const ISO_MONTH = /^(\d{4})-(\d{2})$/;

function utc(day: string): Date {
  const match = ISO_DAY.exec(day);
  if (!match) throw new RangeError(`not an ISO day: ${day}`);
  return new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
}

function iso(date: Date): string {
  return date.toISOString().slice(0, 10);
}

export function isIsoDay(value: string | null | undefined): value is string {
  if (!value || !ISO_DAY.test(value)) return false;
  return iso(utc(value)) === value;
}

export function addDays(day: string, days: number): string {
  const date = utc(day);
  date.setUTCDate(date.getUTCDate() + days);
  return iso(date);
}

/** Days from `a` to `b` (positive when `b` is later). */
export function daysBetween(a: string, b: string): number {
  return Math.round((utc(b).getTime() - utc(a).getTime()) / 86_400_000);
}

/** Monday of the week that holds `day`. */
export function weekStart(day: string): string {
  return addDays(day, -((utc(day).getUTCDay() + 6) % 7));
}

export function monthOf(day: string): string {
  return day.slice(0, 7);
}

export function isMonth(value: string | null | undefined): value is string {
  const match = value ? ISO_MONTH.exec(value) : null;
  return match !== null && Number(match[2]) >= 1 && Number(match[2]) <= 12;
}

export function shiftMonth(month: string, by: number): string {
  const match = ISO_MONTH.exec(month);
  if (!match) throw new RangeError(`not a month: ${month}`);
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1 + by, 1));
  return iso(date).slice(0, 7);
}

export function monthLabel(month: string): string {
  return formatDay(`${month}-01`).split(" ").slice(1).join(" ");
}

/** The month's weeks, Monday first, each of 7 ISO days: whole weeks, so at most 42 days. */
export function monthWeeks(month: string): string[][] {
  const first = `${month}-01`;
  const last = addDays(shiftMonth(month, 1) + "-01", -1);
  const weeks: string[][] = [];
  for (let start = weekStart(first); start <= last; start = addDays(start, 7)) {
    weeks.push(Array.from({ length: 7 }, (_, i) => addDays(start, i)));
  }
  return weeks;
}

/** First and last day of the month's grid: the one calendar request for the month. */
export function monthRange(month: string): { from: string; to: string } {
  const weeks = monthWeeks(month);
  return { from: weeks[0]![0]!, to: weeks[weeks.length - 1]![6]! };
}
