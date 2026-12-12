import type { CSSProperties, ReactNode } from "react";
import { Icon } from "./Icon";

export type TreeProps = {
  /** Accessible name of the list, e.g. "Paper 2 chapters". */
  label: string;
  /** Header labels over the rows' figure columns, e.g. "Topics studied" and "Exam weight". */
  columns?: { progress?: string; aside?: string };
  children: ReactNode;
};

export function Tree({ label, columns, children }: TreeProps) {
  return (
    <ul className="tree margin-grid" aria-label={label}>
      {columns && (
        <li className="tree-head margin-grid">
          <div className="tree-row-line">
            <span />
            <span />
            <span />
            <span className="tree-progress">{columns.progress}</span>
            <span className="tree-aside">{columns.aside}</span>
          </div>
        </li>
      )}
      {children}
    </ul>
  );
}

export type TreeRowProps = {
  /** Plain-text name; used in the toggle's label ("Expand 10 Foreign exchange ..."). */
  name: string;
  /** Rich title; defaults to `name`. */
  title?: ReactNode;
  /** Depth, 0 for top-level rows. */
  level?: number;
  /** Omit for a leaf row (no toggle). */
  expanded?: boolean;
  onToggle?: () => void;
  /** The row's margin cell: pass, date or marks, set in the margin column. */
  margin?: ReactNode;
  /** Usually a <ProgressFraction>. */
  progress?: ReactNode;
  /** Right-hand figure, e.g. a weightage share. */
  aside?: ReactNode;
  badges?: ReactNode;
  /** Controls for the row, e.g. "Practise": right-aligned before the figures, never run into the title. */
  actions?: ReactNode;
  /** Child rows, rendered when expanded. */
  children?: ReactNode;
};

export function TreeRow({
  name,
  title,
  level = 0,
  expanded,
  onToggle,
  margin,
  progress,
  aside,
  badges,
  actions,
  children,
}: TreeRowProps) {
  const expandable = expanded !== undefined;
  return (
    <li className="tree-row margin-grid" data-level={level}>
      <span className="tree-margin">{margin}</span>
      <div className="tree-row-line" style={{ "--level": level } as CSSProperties}>
        {expandable ? (
          <button
            type="button"
            className="tree-toggle"
            aria-expanded={expanded}
            aria-label={`${expanded ? "Collapse" : "Expand"} ${name}`}
            onClick={onToggle}
          >
            <Icon name={expanded ? "collapse" : "expand"} />
          </button>
        ) : (
          <span className="tree-toggle" />
        )}
        <span className="tree-title">
          {title ?? name}
          {badges}
        </span>
        <span className="tree-actions">{actions}</span>
        <span className="tree-progress">{progress}</span>
        <span className="tree-aside">{aside}</span>
      </div>
      {expandable && expanded && children !== undefined && (
        <ul className="tree margin-grid">{children}</ul>
      )}
    </li>
  );
}
