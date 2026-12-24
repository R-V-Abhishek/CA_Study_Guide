import { Link } from "react-router";
import { chapterHref } from "../../lib/links";
import { pagesText } from "../plan/shared";
import { verb, type ChapterRow } from "./chapterRows";
import type { EntryMarks } from "./useEntryMarks";

/** One line per chapter: a tick (today only), what to do, its paper and its pages. */
export function ChapterList({
  rows,
  marks,
  label,
}: {
  rows: readonly ChapterRow[];
  marks?: EntryMarks;
  label: string;
}) {
  return (
    <ul className="chapter-list" aria-label={label}>
      {rows.map((row) => (
        <li key={row.key} data-done={row.done || undefined}>
          {marks && (
            <input
              type="checkbox"
              aria-label={`${verb(row)} ${row.title}: done`}
              checked={row.done}
              disabled={marks.busyKey !== null}
              onChange={(event) => marks.set(row, event.target.checked)}
            />
          )}
          <Link
            className="row-link chapter-list-title"
            to={chapterHref(row.concept.id, { topic: row.entries[0]!.concept.id })}
          >
            {verb(row)} {row.title}
          </Link>
          <span className="chapter-list-paper">Paper {row.concept.paper}</span>
          <span className="chapter-list-pages">{pagesText(row.pages)}</span>
        </li>
      ))}
    </ul>
  );
}
