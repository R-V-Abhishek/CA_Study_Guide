import { Link } from "react-router";
import type { Schemas } from "../../api/client";
import { displayTitle } from "../../lib/format";
import { analysisHref, itemHref } from "../../lib/links";
import { EmptyState, Table, type TableColumn, type TableRow } from "../../ui";
import { attemptLabel, cellFacts, marksText, rowFacts } from "./analysisLogic";

type SlotMap = Schemas["SlotMap"];
type SlotRow = Schemas["SlotRow"];
type SlotCell = Schemas["SlotCell"];

function Cell({ row, cell, paper }: { row: SlotRow; cell: SlotCell; paper: number }) {
  const when = attemptLabel(cell.attempt);
  return (
    <div className="slot-cell">
      {cell.chapters.length > 0 ? (
        <ul className="slot-chapters">
          {cell.chapters.map((c) => (
            <li key={c.chapter.id}>
              {displayTitle(c.chapter.title)}{" "}
              <span className="text-secondary">{marksText(c.marks)}</span>
              {c.either && <span className="text-margin"> either</span>}
            </li>
          ))}
        </ul>
      ) : cell.source_papers.length > 0 ? (
        <p>
          Draws on{" "}
          {cell.source_papers.map((paper, i) => (
            <span key={paper}>
              {i > 0 && ", "}
              <Link to={analysisHref(paper)}>Paper {paper}</Link>
            </span>
          ))}
        </p>
      ) : (
        <p className="text-secondary">
          {paper === 6 ? "No source paper cited" : "No chapter attributed"}
        </p>
      )}
      <p>
        <Link
          to={itemHref(cell.item_id)}
          aria-label={`${cellFacts(cell).join(", ")}: open ${row.number}, ${when}`}
        >
          {cellFacts(cell).join(", ")}
        </Link>
      </p>
    </div>
  );
}

/** Analysis 1: question number by attempt. P6 shows the source papers instead of chapters (O4). */
export function SlotGrid({ data }: { data: SlotMap }) {
  if (data.rows.length === 0) {
    return <EmptyState title="No exam questions held for this paper." />;
  }
  const unattributed = Number(data.unattributed_marks);
  const columns: TableColumn<string>[] = [
    { key: "number", header: "Question" },
    ...data.attempts.map((a) => ({
      key: `a:${a.attempt}`,
      header: a.descriptive_only
        ? `${attemptLabel(a.attempt)} (descriptive only)`
        : attemptLabel(a.attempt),
    })),
    { key: "summary", header: "Most often" },
  ];
  const rows: TableRow<string>[] = data.rows.map((row) => ({
    key: row.number,
    cells: {
      number: (
        <>
          <strong>{row.number}</strong>
          <span className="slot-kind">{rowFacts(row)}</span>
        </>
      ),
      ...Object.fromEntries(
        data.attempts.map((a) => {
          const cell = row.cells.find((c) => c.attempt === a.attempt);
          return [
            `a:${a.attempt}`,
            cell ? (
              <Cell row={row} cell={cell} paper={data.paper} />
            ) : (
              <span className="text-secondary">&mdash;</span>
            ),
          ];
        }),
      ),
      // The row's own heading already says its number and choice.
      summary: row.summary.slice(row.summary.indexOf(": ") + 1).trim(),
    },
  }));
  return (
    <>
      {(unattributed > 0 || data.not_counted > 0) && (
        <p className="text-secondary">
          {unattributed > 0 &&
            `${marksText(data.unattributed_marks)} marks across these papers are not attributed to a chapter. `}
          {data.not_counted > 0 &&
            `${data.not_counted} ${data.not_counted === 1 ? "item is" : "items are"} under review and not counted.`}
        </p>
      )}
      <Table
        caption={`Paper ${data.paper}: question number by attempt`}
        captionHidden
        columns={columns}
        rows={rows}
      />
    </>
  );
}
