import type { ReactNode } from "react";
import { formatPercent } from "../../lib/format";

export type TermGridProps = {
  label: string;
  terms: readonly { term: string; definition: ReactNode }[];
};

export function TermGrid({ label, terms }: TermGridProps) {
  return (
    <dl className="terms" aria-label={label}>
      {terms.map(({ term, definition }) => (
        <div key={term} className="terms-row">
          <dt>{term}</dt>
          <dd>{definition}</dd>
        </div>
      ))}
    </dl>
  );
}

export type ComparisonTableProps = {
  caption: string;
  /** Header of the first column, e.g. "Theory". */
  rowHeader: string;
  /** The 2–4 compared aspects. */
  columns: readonly string[];
  rows: readonly { label: string; cells: readonly ReactNode[] }[];
};

export function ComparisonTable({ caption, rowHeader, columns, rows }: ComparisonTableProps) {
  return (
    <div className="table-wrap" role="region" aria-label={caption} tabIndex={0}>
      <table>
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            <th scope="col">{rowHeader}</th>
            {columns.map((column) => (
              <th key={column} scope="col">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.label}>
              <th scope="row">{row.label}</th>
              {row.cells.map((cell, i) => (
                <td key={columns[i] ?? i}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export type FlowStep = { id: string; text: ReactNode; children?: readonly FlowStep[] };

export type FlowProps = {
  label: string;
  /** row: a chain of boxes and arrows; tree: steps that branch into children. */
  layout?: "row" | "tree";
  steps: readonly FlowStep[];
};

function FlowTree({ steps }: { steps: readonly FlowStep[] }) {
  return (
    <ul className="flow-tree">
      {steps.map((step) => (
        <li key={step.id}>
          <span className="flow-step">{step.text}</span>
          {step.children && step.children.length > 0 && <FlowTree steps={step.children} />}
        </li>
      ))}
    </ul>
  );
}

/** Boxes and arrows drawn in HTML and CSS (no Mermaid). */
export function Flow({ label, layout = "row", steps }: FlowProps) {
  if (layout === "tree") {
    return (
      <div className="flow flow-tree-wrap" role="group" aria-label={label}>
        <FlowTree steps={steps} />
      </div>
    );
  }
  return (
    <ol className="flow flow-row" aria-label={label}>
      {steps.map((step) => (
        <li key={step.id} className="flow-step">
          {step.text}
        </li>
      ))}
    </ol>
  );
}

export type FormulaProps = {
  /** Pre-rendered MathML (Temml, at the time the sheet is stored; U12). Trusted input only. */
  mathml: string;
  /** Block display (default) or inline in a sentence. */
  display?: boolean;
  /** Spoken name, e.g. "Covered interest rate parity". */
  label?: string;
};

export function Formula({ mathml, display = true, label }: FormulaProps) {
  const Tag = display ? "div" : "span";
  return (
    <Tag
      className={display ? "formula" : "formula formula-inline"}
      role={label ? "group" : undefined}
      aria-label={label}
      tabIndex={display ? 0 : undefined}
      dangerouslySetInnerHTML={{ __html: mathml }}
    />
  );
}

export type WorkedExampleProps = {
  title: string;
  given: ReactNode;
  steps: readonly ReactNode[];
  /** The result, double-ruled like a total. */
  answer: ReactNode;
  cite?: ReactNode;
};

export function WorkedExample({ title, given, steps, answer, cite }: WorkedExampleProps) {
  return (
    <div className="worked">
      <h3>
        {title} {cite}
      </h3>
      <div className="worked-given">{given}</div>
      <ol>
        {steps.map((step, i) => (
          <li key={i}>{step}</li>
        ))}
      </ol>
      <p className="worked-answer">
        Answer: <span className="total">{answer}</span>
      </p>
    </div>
  );
}

export type WeightBarProps = {
  label: string;
  /** Percent of the paper, e.g. 13.5. */
  share: number;
  /** The bar's full width in percent, e.g. the largest chapter's share; say so in `note`. */
  scaleMax: number;
  note?: ReactNode;
};

export function WeightBar({ label, share, scaleMax, note }: WeightBarProps) {
  const width = scaleMax > 0 ? Math.min(100, (share / scaleMax) * 100) : 0;
  return (
    <div className="weight">
      <div className="weight-line">
        <span>{label}</span>
        <span className="weight-track" aria-hidden="true">
          <span className="weight-fill" style={{ width: `${width}%` }} />
        </span>
        <span>{formatPercent(share)}</span>
      </div>
      {note !== undefined && <p className="weight-note">{note}</p>}
    </div>
  );
}

export type ExamHookProps = { children: ReactNode; cite?: ReactNode };

/** The amber callout; used only on revision sheets. */
export function ExamHook({ children, cite }: ExamHookProps) {
  return (
    <aside className="hook" aria-label="Exam hook">
      <strong>Exam hook.</strong> {children} {cite}
    </aside>
  );
}
