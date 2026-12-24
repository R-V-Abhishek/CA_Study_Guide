/**
 * Links that cross page owners. `sourcePageHref` was frozen in F0; the rest in F1/F2 L0.
 * Lanes link to each other's pages only through these helpers (F1/F2 contract 3).
 */
export function sourcePageHref(documentId: number, page: number): string {
  return `/library/documents/${documentId}/pages/${page}`;
}

/** The reader: one item beside its source page (F1, lane A). */
export function itemHref(itemId: number): string {
  return `/library/items/${itemId}`;
}

/** A concept's page in the library: its items and update links (F1, lane A). */
export function conceptHref(conceptId: number): string {
  return `/library/concepts/${conceptId}`;
}

export type ChapterView = "read" | "questions" | "notes";

/** A chapter's page (U1): reading, questions and notes, opened at a topic when given. */
export function chapterHref(
  conceptId: number,
  at: { topic?: number; view?: ChapterView } = {},
): string {
  const params = new URLSearchParams();
  if (at.topic !== undefined && at.topic !== conceptId) params.set("topic", String(at.topic));
  if (at.view !== undefined && at.view !== "read") params.set("view", at.view);
  const query = params.toString();
  return `${conceptHref(conceptId)}${query ? `?${query}` : ""}`;
}

/** A document's page in the library (F1, lane A). */
export function documentHref(documentId: number): string {
  return `/library/documents/${documentId}`;
}

/** A revision sheet; `section` scrolls to one of its numbered sections (R1, lane C). */
export function sheetHref(sheetId: number, section?: string): string {
  return section === undefined ? `/revise/${sheetId}` : `/revise/${sheetId}#section-${section}`;
}

/** The revision sheets of one paper (R1, lane C). */
export function reviseHref(paper?: number): string {
  return paper === undefined ? "/revise" : `/revise?paper=${paper}`;
}

export type PracticeMode = "unattempted" | "weak" | "any";
export type PracticeTarget = { concept: number } | { document: number };

/** A practice session on a concept subtree or a document (F1, lane B). */
export function practiceHref(target: PracticeTarget, mode: PracticeMode = "unattempted"): string {
  const params = new URLSearchParams(
    "concept" in target
      ? { concept: String(target.concept), mode }
      : { document: String(target.document), mode },
  );
  return `/practice/session?${params.toString()}`;
}

/** A running or finished mock (F1, lane B). */
export function mockHref(mockId: number): string {
  return `/mocks/${mockId}`;
}

/** One calendar day, planned against learnt (F2, lane C). `day` is an ISO date. */
export function dayHref(day: string): string {
  return `/plan/days/${day}`;
}

/** The marking tree, opened at a concept when given (F2, lane C). */
export function topicsHref(conceptId?: number): string {
  return conceptId === undefined ? "/plan/topics" : `/plan/topics?concept=${conceptId}`;
}

/** The plan's draft preview (F2; F12 polish). */
export function draftHref(): string {
  return "/plan/draft";
}

export type AnalysisView =
  | "slots"
  | "heatmap"
  | "declared"
  | "abc"
  | "types"
  | "skip"
  | "provisions"
  | "overlap"
  | "mistakes";

/** The exam analysis: the marks-at-risk list, or one paper's views (A1, lane E). */
export function analysisHref(paper?: number, view?: AnalysisView): string {
  if (paper === undefined) return "/analysis";
  return view === undefined ? `/analysis/${paper}` : `/analysis/${paper}?view=${view}`;
}
