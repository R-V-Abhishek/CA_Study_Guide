import type { ReactNode } from "react";

export type TableColumn<K extends string> = {
  key: K;
  header: string;
  /** Figures align to the end. */
  align?: "start" | "end";
};

export type TableRow<K extends string> = { key: string | number; cells: Record<K, ReactNode> };

export type TableProps<K extends string> = {
  /** Names the table (and its scroll region). */
  caption: string;
  /** Keep the caption for screen readers only. */
  captionHidden?: boolean;
  columns: readonly TableColumn<K>[];
  rows: readonly TableRow<K>[];
  /** Shown instead of the body when there are no rows. */
  empty?: ReactNode;
};

/** A ruled table; it scrolls inside its own box so the page never scrolls sideways. */
export function Table<K extends string>({
  caption,
  captionHidden = false,
  columns,
  rows,
  empty,
}: TableProps<K>) {
  return (
    <div className="table-wrap" role="region" aria-label={caption} tabIndex={0}>
      <table>
        <caption className={captionHidden ? "sr-only" : undefined}>{caption}</caption>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column.key} scope="col" data-align={column.align ?? "start"}>
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && empty !== undefined ? (
            <tr>
              <td colSpan={columns.length}>{empty}</td>
            </tr>
          ) : (
            rows.map((row) => (
              <tr key={row.key}>
                {columns.map((column) => (
                  <td key={column.key} data-align={column.align ?? "start"}>
                    {row.cells[column.key]}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
