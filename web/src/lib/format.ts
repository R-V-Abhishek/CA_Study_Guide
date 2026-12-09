/**
 * Display formats (F0 contract 7). Dates read `6 Dec 2026` in the owner's zone (Asia/Kolkata);
 * figures use Indian grouping (`1,00,000`); rupees never wrap (`₹` + no-break space).
 * Month names come from a fixed table: ICU varies by engine (some print "Sept").
 */
export const OWNER_TIME_ZONE = "Asia/Kolkata";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const NBSP = " ";

const grouping = new Intl.NumberFormat("en-IN");
const ownerParts = new Intl.DateTimeFormat("en-IN", {
  timeZone: OWNER_TIME_ZONE,
  year: "numeric",
  month: "numeric",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

function parseDay(day: string): { year: number; month: number; date: number } {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
  if (!match) throw new RangeError(`not an ISO day: ${day}`);
  return { year: Number(match[1]), month: Number(match[2]), date: Number(match[3]) };
}

/** An API day (`2026-12-06`, already the owner's calendar day) as `6 Dec 2026`. */
export function formatDay(day: string, options: { year?: boolean } = {}): string {
  const { year, month, date } = parseDay(day);
  const text = `${date} ${MONTHS[month - 1]}`;
  return options.year === false ? text : `${text} ${year}`;
}

/** The weekday of an API day, e.g. `Mon`, independent of the browser's zone. */
export function formatWeekday(day: string): string {
  const { year, month, date } = parseDay(day);
  return ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][
    new Date(Date.UTC(year, month - 1, date)).getUTCDay()
  ]!;
}

/** A UTC timestamp from the API as the owner's local date and time: `6 Dec 2026, 14:05`. */
export function formatDateTime(timestamp: string | Date): string {
  const parts = Object.fromEntries(
    ownerParts.formatToParts(new Date(timestamp)).map((part) => [part.type, part.value]),
  );
  return `${parts.day} ${MONTHS[Number(parts.month) - 1]} ${parts.year}, ${parts.hour}:${parts.minute}`;
}

/** A figure with Indian grouping: 100000 → `1,00,000`. */
export function formatNumber(value: number | string, fractionDigits?: number): string {
  const number = typeof value === "string" ? Number(value) : value;
  if (fractionDigits === undefined) return grouping.format(number);
  return new Intl.NumberFormat("en-IN", {
    minimumFractionDigits: fractionDigits,
    maximumFractionDigits: fractionDigits,
  }).format(number);
}

/** Rupees that never wrap: `₹ 1,00,000` with a no-break space. */
export function formatRupees(value: number | string, fractionDigits?: number): string {
  return `₹${NBSP}${formatNumber(value, fractionDigits)}`;
}

/** A percentage such as a weightage share: 13.5 → `13.50%`. */
export function formatPercent(value: number | string, fractionDigits = 2): string {
  return `${formatNumber(value, fractionDigits)}%`;
}
