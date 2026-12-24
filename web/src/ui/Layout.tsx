import { useId, type ReactNode } from "react";

export type PageProps = {
  /** The page's h1. */
  title: string;
  /** Keep the h1 for assistive technology only, where the page's content is its own heading. */
  titleHidden?: boolean;
  /** One line of context under the title. */
  context?: ReactNode;
  /** The header's margin note, e.g. today's date on Today. */
  margin?: ReactNode;
  /** Page-level actions, set beside the title. */
  actions?: ReactNode;
  children?: ReactNode;
};

/**
 * Every page's frame: header plus content, laid on the page grid (content, then a notes column at
 * the right). Rows must be direct children of the Page, a Column, a Panel or a Tree (see
 * styles/components.css).
 */
export function Page({
  title,
  titleHidden = false,
  context,
  margin,
  actions,
  children,
}: PageProps) {
  if (titleHidden) {
    return (
      <div className="page">
        <h1 className="sr-only">{title}</h1>
        {children}
      </div>
    );
  }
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
 * A titled section with no box. Margin rows and trees placed directly inside keep their notes in
 * the page's notes column.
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

export type ColumnsProps = {
  start: ReactNode;
  end: ReactNode;
  /** Give the second column more room, e.g. for a grid of papers. */
  wide?: "end";
};

/** Two columns side by side on a laptop, stacked when narrow (U1). Each keeps its own notes. */
export function Columns({ start, end, wide }: ColumnsProps) {
  return (
    <div className="columns" data-wide={wide}>
      <div className="column">{start}</div>
      <div className="column">{end}</div>
    </div>
  );
}
