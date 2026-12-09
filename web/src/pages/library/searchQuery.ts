/**
 * What goes to `/api/search`. A bare section number such as `194J` or `115BAA` names no kind of
 * citation on its own (the API reads "section 194J"), so it is sent as a section.
 */
export function apiQuery(raw: string): string {
  const text = raw.trim();
  return /^\d{1,4}[A-Za-z]{0,4}(\(\w+\))*$/.test(text) ? `section ${text}` : text;
}
