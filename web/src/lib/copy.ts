/**
 * Plain sentences for the extraction checks behind an Attention entry (F12 polish C6).
 *
 * The API's `reason` for an extract problem is `"name: detail; name: detail"`, where `name` is a
 * check from `castudy/extract/checks.py`. The sentences say what is wrong with the item and what
 * to do; the raw detail stays available as the title text for debugging.
 */
export const CHECK_SENTENCES: Record<string, string> = {
  text: "The question text is too short. Check it against the source page.",
  mcq: "The multiple-choice options or answer key didn't extract cleanly. Check the source page.",
  marks: "No marks were found for this question.",
  extractor:
    "The text layer mixed parts of this question or its answer. Read it on the source page.",
  pages: "The item points at pages the document doesn't have.",
  ocr_quality: "The scanned text is hard to read. Use the source page.",
  has_table: "The source page has a table. Read it there.",
  hyphenation: "A word is split across a line break in the text.",
  pairing: "The answer wasn't matched to this question. Find it on the source page.",
  empty: "No questions were found in this document.",
  numbering: "The question numbers skip or repeat.",
  marks_total: "The marks don't add up to the paper's total.",
};

/** Details that read better more specifically than their check's general sentence. */
const DETAIL_SENTENCES: readonly [check: string, startsWith: string, sentence: string][] = [
  ["mcq", "no key", "The answer key for this multiple-choice question wasn't found."],
  ["mcq", "an option holds", "One option swallowed the next question's options."],
  ["pairing", "no answer", "The answer for this question wasn't found."],
];

export type ExplainedCheck = { sentence: string; detail: string };

/** Each failed check in an extract-problem reason, in plain words. */
export function explainProblems(reason: string): ExplainedCheck[] {
  return reason
    .split("; ")
    .filter((part) => part.trim() !== "")
    .map((part) => {
      const at = part.indexOf(": ");
      const check = at > 0 ? part.slice(0, at) : part;
      const detail = at > 0 ? part.slice(at + 2) : "";
      const specific = DETAIL_SENTENCES.find(
        ([c, start]) => c === check && detail.startsWith(start),
      );
      return {
        sentence:
          specific?.[2] ?? CHECK_SENTENCES[check] ?? "This item needs a look on its source page.",
        detail: part,
      };
    });
}
