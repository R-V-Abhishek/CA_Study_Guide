import { useId, type ReactNode } from "react";

export type PageProps = {
  /** The page's h1. */
  title: string;
  /** One line of context under the title. */
  context?: ReactNode;
  /** The header's margin note, e.g. today's date on Today. */
  margin?: ReactNode;
  /** Page-level actions, set beside the title. */
  actions?: ReactNode;
  children?: ReactNode;
};

/**
 * Every page's frame: header plus content, laid on the margin grid. The margin is a grid
 * column (left of the red rule) that rows place cells into (F0 contract 7, S5). Rows must be
 * direct children of the Page, a Panel or a Tree (see styles/components.css).
 */
export function Page({ title, context, margin, actions, children }: PageProps) {
  return (
    <div className="page">
      <header className="page-head margin-row">
        <div className="margin-cell">{margin}</div>
        <div className="margin-content">
          <div className="page-title">
            <h1>{title}</h1>
            {actions}
          </div>
          {context !== undefined && <p className="page-context">{context}</p>}
        </div>
      </header>
      {children}
    </div>
  );
}

export type PanelProps = {
  /** The panel's h2. */
  title: string;
  /** Quiet text or controls at the right of the heading. */
  aside?: ReactNode;
  /** A margin note beside the panel heading. */
  margin?: ReactNode;
  children?: ReactNode;
};

/**
 * A section marked by a 2 px ink top rule (no shadowed cards). Margin rows and trees placed
 * directly inside keep their margin cells in the page's margin column.
 */
export function Panel({ title, aside, margin, children }: PanelProps) {
  const id = useId();
  return (
    <section className="panel margin-row margin-grid" aria-labelledby={id}>
      <div className="margin-cell">{margin}</div>
      <div className="margin-content">
        <div className="panel-head">
          <h2 id={id}>{title}</h2>
          {aside !== undefined && <div className="panel-aside">{aside}</div>}
        </div>
      </div>
      {children}
    </section>
  );
}

export type MarginRowProps = {
  /** What an accountant writes in the margin: a date, a pass, marks. */
  note?: ReactNode;
  children: ReactNode;
};

/** Any row with a margin note, aligned to the page's margin column. */
export function MarginRow({ note, children }: MarginRowProps) {
  return (
    <div className="margin-row">
      <div className="margin-cell">{note}</div>
      <div className="margin-content">{children}</div>
    </div>
  );
}
