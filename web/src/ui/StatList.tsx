import type { ReactNode } from "react";

export type StatListProps = {
  /** Accessible name, e.g. "Draft summary". */
  label: string;
  /** Each figure with the words that say what it counts, kept on one line. */
  items: readonly { value: ReactNode; label: string }[];
};

/** Figures with their labels (F12 polish C3): a `dl` whose term and value share a row. */
export function StatList({ label, items }: StatListProps) {
  return (
    <dl className="stat-list" aria-label={label}>
      {items.map((item) => (
        <div key={item.label} className="stat">
          <dt>{item.label}</dt>
          <dd>{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}
