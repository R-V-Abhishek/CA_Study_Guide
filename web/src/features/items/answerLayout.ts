/**
 * Answer-text layout (F1/F2 S2, owner decision F12-2 (c)): extracted text is hard-wrapped PDF
 * lines, so lines are reflowed into paragraphs, list markers start a new paragraph, and lines
 * holding runs of 3+ spaces become table rows with their figures right-aligned.
 *
 * A heuristic over extracted text: `AnswerText` always offers "Show as printed" (verbatim), and
 * the source page stays beside it. Pure and deterministic; tested in tests/unit.
 */

export type AnswerBlock =
  { type: "paragraph"; text: string } | { type: "table"; rows: { cells: string[] }[] };

/** A list or step marker that starts a new paragraph: (i), (a), 1., Step 2, Note, ... */
const MARKER =
  /^\s*(\(([ivxlc]+|[a-z]|\d+)\)|[ivx]+\.|\d+[.)]|[a-z][.)]|[•\-–]|Step\s+\d+|Note|Working Note|W\.?N\.?|Answer|Ans\.)(\s|:|$)/i;
/** A marker followed by 2+ spaces: the spaces are layout, not a table column. */
const LEAD = /^(\s*(?:\(([ivxlc]+|[a-z]|\d+)\)|[ivx]+\.|\d+[.)]|[a-z][.)]|[•\-–]))\s{2,}/i;
const TABLE_ROW = /\S {3,}\S/;
const NUMERIC_CELL =
  /^[(\-–]?\s*[₹€$]?\s*[\d,]+(\.\d+)?\s*[)%]?$|^[₹€$]\s*[\d,.]+$|^(Nil|Dr\.|Cr\.)$/;

/** True for a cell that is a figure (₹ 1,20,000, (1,50,000), 12.5%, Nil, Dr.); right-aligned. */
export function isFigure(cell: string): boolean {
  return NUMERIC_CELL.test(cell.trim());
}

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)] ?? 0;
}

export function answerBlocks(text: string): AnswerBlock[] {
  const lines = text.split("\n").map((line) => line.trim().replace(LEAD, "$1 "));
  const prose = lines.filter((line) => line.length > 20 && !TABLE_ROW.test(line));
  const width = median(prose.map((line) => line.length)) || 70;
  const blocks: AnswerBlock[] = [];
  let paragraph: string | null = null;
  let table: { cells: string[] }[] | null = null;
  let previous = "";
  const flushParagraph = () => {
    if (paragraph !== null) blocks.push({ type: "paragraph", text: paragraph });
    paragraph = null;
  };
  const flushTable = () => {
    if (table !== null) blocks.push({ type: "table", rows: table });
    table = null;
  };

  lines.forEach((line, index) => {
    if (!line) {
      flushParagraph();
      flushTable();
      previous = "";
      return;
    }
    if (TABLE_ROW.test(line)) {
      flushParagraph();
      table ??= [];
      table.push({ cells: line.split(/ {3,}/) });
      previous = line;
      return;
    }
    // A plain line between two table rows is the previous row's wrapped label.
    const next = lines[index + 1] ?? "";
    if (table !== null && !MARKER.test(line) && TABLE_ROW.test(next)) {
      const row = table[table.length - 1];
      if (row) {
        row.cells[0] = `${row.cells[0] ?? ""} ${line}`;
        return;
      }
    }
    flushTable();
    const ended = /[.:;?]$/.test(previous) && previous.length < 0.8 * width;
    const heading =
      previous !== "" &&
      !/[.:;,?]$/.test(previous) &&
      previous.length < 0.5 * width &&
      /^[A-Z]/.test(previous) &&
      /^[A-Z]/.test(line);
    if (paragraph !== null && !(MARKER.test(line) || ended || heading)) {
      paragraph += (paragraph.endsWith("-") ? "" : " ") + line;
    } else {
      flushParagraph();
      paragraph = line;
    }
    previous = line;
  });
  flushParagraph();
  flushTable();
  return blocks;
}
