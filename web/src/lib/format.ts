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

/** A document attempt (`2026-05`) as `May 2026`. */
export function formatMonth(attempt: string): string {
  const match = /^(\d{4})-(\d{2})$/.exec(attempt);
  if (!match) throw new RangeError(`not an attempt month: ${attempt}`);
  return `${MONTHS[Number(match[2]) - 1]} ${match[1]}`;
}

// Acronyms and proper nouns kept as written when an ALL CAPS title is recased (F12 polish P1).
const ACRONYMS = new Map(
  [
    "Ind AS",
    "FTP",
    "GST",
    "IGST",
    "CGST",
    "NBFC",
    "NBFCs",
    "TDS",
    "TCS",
    "SEBI",
    "FEMA",
    "LLP",
    "India",
    "Indian",
  ].map((word) => [word.toUpperCase(), word]),
);

/**
 * A concept title for display (F12 polish P1): titles printed in ALL CAPS read in sentence
 * case with their acronyms kept ("IND AS ON ASSETS" → "Ind AS on assets"); any other title is
 * returned unchanged. The stored title is never altered.
 */
export function displayTitle(title: string): string {
  if (!/[A-Z]{4}/.test(title) || title !== title.toUpperCase()) return title;
  const words = title.toLowerCase().split(/(\s+)/);
  const out: string[] = [];
  for (let i = 0; i < words.length; i++) {
    const word = words[i]!;
    const pair = `${word} ${words[i + 2] ?? ""}`.toUpperCase();
    if (words[i + 1]?.trim() === "" && ACRONYMS.has(pair)) {
      out.push(ACRONYMS.get(pair)!);
      i += 2;
      continue;
    }
    const bare = word.replace(/[^a-z]/g, "").toUpperCase();
    const known = ACRONYMS.get(bare);
    out.push(known ? word.replace(/[a-z]+/, known) : word);
  }
  const text = out.join("");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** A UTC timestamp from the API as the owner's local date only: `6 Dec 2026`. */
export function formatDate(timestamp: string | Date): string {
  return formatDateTime(timestamp).split(",")[0]!;
}

/** `formatDate` without the year when it is the year of `now`, e.g. `30 Sep`; fits one margin line. */
export function formatShortDate(timestamp: string | Date, now: Date = new Date()): string {
  const date = formatDate(timestamp);
  return date.endsWith(` ${formatDate(now).slice(-4)}`) ? date.slice(0, -5) : date;
}
