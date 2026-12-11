/** The Weeks view's pure layout: which weeks show, and where empty past days fold. */
import { formatDay } from "../../lib/format";
import { monthOf, monthWeeks, weekStart } from "./dates";

export type Segment =
  | { kind: "day"; day: string }
  /** A run of past days with nothing planned or learnt, shown as one line. */
  | { kind: "fold"; from: string; to: string };

/**
 * The month's weeks to show. In the current month the view starts at the current week;
 * earlier weeks come back with `showEarlier`. `hidden` counts the weeks left out.
 */
export function visibleWeeks(
  month: string,
  today: string,
  showEarlier: boolean,
): { weeks: string[][]; hidden: number } {
  const all = monthWeeks(month);
  if (showEarlier || monthOf(today) !== month) return { weeks: all, hidden: 0 };
  const weeks = all.filter((week) => week[6]! >= weekStart(today));
  return { weeks, hidden: all.length - weeks.length };
}

/** Days in order, with each run of empty past days folded into one segment. */
export function buildSegments(
  weeks: readonly string[][],
  today: string,
  isEmpty: (day: string) => boolean,
): Segment[] {
  const segments: Segment[] = [];
  for (const day of weeks.flat()) {
    if (day < today && isEmpty(day)) {
      const last = segments[segments.length - 1];
      if (last?.kind === "fold") last.to = day;
      else segments.push({ kind: "fold", from: day, to: day });
    } else {
      segments.push({ kind: "day", day });
    }
  }
  return segments;
}

/** `1–10 Dec`, `28 Nov–3 Dec` or `10 Dec`. */
export function foldLabel(from: string, to: string): string {
  if (from === to) return formatDay(from, { year: false });
  if (monthOf(from) === monthOf(to)) {
    return `${Number(from.slice(8))}–${formatDay(to, { year: false })}`;
  }
  return `${formatDay(from, { year: false })}–${formatDay(to, { year: false })}`;
}
