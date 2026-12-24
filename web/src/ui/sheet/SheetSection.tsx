import { useId, type ReactNode } from "react";

export type SheetSectionProps = {
  /** Section number in the study material, e.g. "10.8". */
  number: string;
  title: string;
  /** The citation line: which chapter and pages the section summarises. */
  citation: ReactNode;
  /** One line under the title. */
  subtitle?: string;
  /** The element id, so section chips can link to it. */
  anchor?: string;
  /** Show the "Drafted summary" label on the section (a sheet shows it once, at its head). */
  drafted?: boolean;
  /** Content above the blocks, e.g. the section's exam strip. */
  lead?: ReactNode;
  /** Short notes beside the blocks: exam hooks, common mistakes, memory aids. */
  notes?: ReactNode;
  children: ReactNode;
};

/** One numbered sheet panel. Always labelled as a drafted summary (2.0-plan exception). */
export function SheetSection({
  number,
  title,
  citation,
  subtitle,
  anchor,
  drafted = true,
  lead,
  notes,
  children,
}: SheetSectionProps) {
  const id = useId();
  return (
    <section className="sheet-section" id={anchor} aria-labelledby={id}>
      <div className="panel-head">
        <h2 id={id}>
          {number} {title}
        </h2>
        {drafted && <span className="drafted">Drafted summary, check against source</span>}
      </div>
      {subtitle && <p className="sheet-subtitle">{subtitle}</p>}
      {lead}
      <div className="sheet-body">
        <div className="sheet-grid">{children}</div>
        {notes !== undefined && <div className="sheet-notes">{notes}</div>}
      </div>
      <p className="sheet-citation">{citation}</p>
    </section>
  );
}

export type SheetBlockProps = {
  title: string;
  /** Usually one or more <SourceCite>. */
  cite?: ReactNode;
  /** Span the full width of the sheet grid. */
  wide?: boolean;
  /** Controls beside the title, e.g. the flag button. */
  tools?: ReactNode;
  children: ReactNode;
};

/** A titled block inside a SheetSection, with its citation under the content. */
export function SheetBlock({ title, cite, wide = false, tools, children }: SheetBlockProps) {
  return (
    <div className={wide ? "sheet-block sheet-block-wide" : "sheet-block"}>
      <div className="sheet-block-head">
        <h3>{title}</h3>
        {tools}
      </div>
      {children}
      {cite && <p className="sheet-block-cite">{cite}</p>}
    </div>
  );
}
