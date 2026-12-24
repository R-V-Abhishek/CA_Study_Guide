/** The timed papers as a grid (U1): one row per attempt and kind, one column per CA Final paper. */
import type { Schemas } from "../../api/client";
import { attemptLabel, categoryLabel } from "../practice/practiceLogic";

type DocumentSummary = Schemas["DocumentSummary"];

export const PAPER_SHORT: Readonly<Record<number, string>> = {
  1: "FR",
  2: "AFM",
  3: "Audit",
  4: "DT",
  5: "IDT",
  6: "IBS",
};

export type GridRow = {
  key: string;
  attempt: string | null;
  kind: string;
  /** Documents by paper; more than one when a paper was published in several files. */
  papers: Map<number, DocumentSummary[]>;
};

export type GridAttempt = { attempt: string | null; label: string; rows: GridRow[] };

/** "Exam", "Mock test 1", "Mock test 2" or the category's own name. */
export function kindLabel(doc: Pick<DocumentSummary, "category" | "title">): string {
  if (doc.category === "question_paper" || doc.category === "suggested_answer") return "Exam";
  if (doc.category !== "mtp") return categoryLabel(doc.category);
  const series = /Series\b[^A-Za-z0-9]*(?:â€“)?\s*(III|II|I|[123])\b/i.exec(doc.title)?.[1];
  if (series === undefined) return "Mock test";
  const number = /^\d$/.test(series) ? series : String(series.length);
  return `Mock test ${number}`;
}

/** Newest attempt first; inside one, the exam before the mock tests. Papers without a number
 * have no column, so they come back in `loose` and the page lists them by title. */
export function paperGrid(docs: readonly DocumentSummary[]): {
  attempts: GridAttempt[];
  loose: DocumentSummary[];
} {
  const rows = new Map<string, GridRow>();
  const loose: DocumentSummary[] = [];
  for (const doc of docs) {
    if (doc.paper === null || !(doc.paper in PAPER_SHORT)) {
      loose.push(doc);
      continue;
    }
    const kind = kindLabel(doc);
    const key = `${doc.attempt ?? ""}|${kind}`;
    const row = rows.get(key) ?? {
      key,
      attempt: doc.attempt,
      kind,
      papers: new Map<number, DocumentSummary[]>(),
    };
    rows.set(key, row);
    row.papers.set(doc.paper, [...(row.papers.get(doc.paper) ?? []), doc]);
  }
  const attempts = new Map<string, GridAttempt>();
  for (const row of rows.values()) {
    const key = row.attempt ?? "";
    const group = attempts.get(key) ?? {
      attempt: row.attempt,
      label: row.attempt ? attemptLabel(row.attempt) : "No date",
      rows: [],
    };
    attempts.set(key, group);
    group.rows.push(row);
  }
  const sorted = [...attempts.entries()].sort(([a], [b]) => b.localeCompare(a));
  for (const [, group] of sorted) group.rows.sort((a, b) => a.kind.localeCompare(b.kind));
  return { attempts: sorted.map(([, group]) => group), loose };
}
