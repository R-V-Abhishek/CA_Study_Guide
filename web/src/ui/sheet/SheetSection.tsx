import { useId, type ReactNode } from "react";

export type SheetSectionProps = {
  /** Section number in the study material, e.g. "10.8". */
  number: string;
  title: string;
  /** The citation line: which chapter and pages the section summarises. */
  citation: ReactNode;
  children: ReactNode;
};

/** One numbered sheet panel. Always labelled as a drafted summary (2.0-plan exception). */
export function SheetSection({ number, title, citation, children }: SheetSectionProps) {
  const id = useId();
  return (
    <section className="panel sheet-section" aria-labelledby={id}>
      <div className="panel-head">
        <h2 id={id}>
          {number} {title}
        </h2>
        <span className="drafted">Drafted summary, check against source</span>
      </div>
      <p className="sheet-citation">{citation}</p>
      <div className="sheet-grid">{children}</div>
    </section>
  );
}

export type SheetBlockProps = {
  title: string;
  /** Usually one or more <SourceCite>. */
  cite?: ReactNode;
  /** Span the full width of the sheet grid. */
  wide?: boolean;
  children: ReactNode;
};

/** A titled block inside a SheetSection, with its citation beside the title. */
export function SheetBlock({ title, cite, wide = false, children }: SheetBlockProps) {
  return (
    <div className={wide ? "sheet-block sheet-block-wide" : "sheet-block"}>
      <h3>
        {title} {cite}
      </h3>
      {children}
    </div>
  );
}
