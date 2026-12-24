import { useState, type ReactNode } from "react";
import { formatPercent } from "../../lib/format";
import { TextLink } from "../TextLink";
import { richText } from "./richText";

/**
 * Recall mode: the content is blurred and unreadable until tapped. Reveals are kept per
 * mounted block, so remounting the sheet (toggling the mode) hides them again.
 */
function Recallable({
  recall,
  name,
  children,
}: {
  recall: boolean;
  name: string;
  children: ReactNode;
}) {
  const [shown, setShown] = useState(false);
  if (!recall || shown) return <>{children}</>;
  return (
    <button type="button" className="recall" onClick={() => setShown(true)}>
      <span className="sr-only">Show {name}</span>
      <span aria-hidden="true">{children}</span>
    </button>
  );
}

export type TermGridProps = {
  label: string;
  /** `shown` draws the term when plain text is not enough, e.g. a symbol with a subscript. */
  terms: readonly { term: string; shown?: ReactNode; definition: ReactNode; cite?: ReactNode }[];
  /** Recall mode: definitions stay blurred until tapped. */
  recall?: boolean;
};

export function TermGrid({ label, terms, recall = false }: TermGridProps) {
  return (
    <dl className="terms" aria-label={label}>
      {terms.map(({ term, shown, definition, cite }) => (
        <div key={term} className="terms-row">
          <dt>{shown ?? term}</dt>
          <dd>
            <Recallable recall={recall} name={`definition of ${term}`}>
              {definition}
            </Recallable>
            {cite !== undefined && <> {cite}</>}
          </dd>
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

export type FlowStep = {
  id: string;
  text: ReactNode;
  /** The label on the arrow into this step, e.g. "Yes". */
  edge?: string;
  children?: readonly FlowStep[];
};

export type FlowProps = {
  label: string;
  /** row: a chain of boxes and arrows; tree and decision: steps that branch into children. */
  layout?: "row" | "tree" | "decision";
  steps: readonly FlowStep[];
};

function FlowTree({ steps }: { steps: readonly FlowStep[] }) {
  return (
    <ul className="flow-tree">
      {steps.map((step) => (
        <li key={step.id}>
          {step.edge !== undefined && <span className="flow-edge">{step.edge}</span>}
          <span className="flow-step">{step.text}</span>
          {step.children && step.children.length > 0 && <FlowTree steps={step.children} />}
        </li>
      ))}
    </ul>
  );
}

/** Boxes and arrows drawn in HTML and CSS (no Mermaid). */
export function Flow({ label, layout = "row", steps }: FlowProps) {
  if (layout === "tree" || layout === "decision") {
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
          {step.edge !== undefined && <span className="flow-edge">{step.edge}</span>}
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
  /** Leave the heading out when the block around it already shows the title. */
  titleHidden?: boolean;
  given: ReactNode;
  steps: readonly ReactNode[];
  /** The result, double-ruled like a total. */
  answer: ReactNode;
  /** An optional small table of the given figures. */
  grid?: { columns: readonly string[]; rows: readonly (readonly string[])[] };
  cite?: ReactNode;
  /** Recall mode: the answer stays blurred until tapped. */
  recall?: boolean;
};

export function WorkedExample({
  title,
  titleHidden = false,
  given,
  steps,
  answer,
  grid,
  cite,
  recall = false,
}: WorkedExampleProps) {
  return (
    <div className="worked">
      {!titleHidden && (
        <h3>
          {title} {cite}
        </h3>
      )}
      <div className="worked-given">{given}</div>
      {grid && (
        <div
          className="table-wrap"
          role="region"
          aria-label={`${title}: given figures`}
          tabIndex={0}
        >
          <table>
            <thead>
              <tr>
                {grid.columns.map((column, i) => (
                  <th key={`${column}-${i}`} scope="col">
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {grid.rows.map((row, r) => (
                <tr key={r}>
                  {row.map((cell, c) => (
                    <td key={c}>{cell}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <ol>
        {steps.map((step, i) => (
          <li key={i}>{step}</li>
        ))}
      </ol>
      <p className="worked-answer">
        Answer:{" "}
        <Recallable recall={recall} name="the answer">
          <span className="total">{answer}</span>
        </Recallable>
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
  /** ICAI's declared range, drawn as a band behind the bar. */
  range?: { low: number; high: number };
  note?: ReactNode;
};

export function WeightBar({ label, share, scaleMax, range, note }: WeightBarProps) {
  const pct = (value: number) => (scaleMax > 0 ? Math.min(100, (value / scaleMax) * 100) : 0);
  return (
    <div className="weight">
      <div className="weight-line">
        <span>{label}</span>
        <span className="weight-track" aria-hidden="true">
          {range && (
            <span
              className="weight-range"
              style={{ left: `${pct(range.low)}%`, width: `${pct(range.high) - pct(range.low)}%` }}
            />
          )}
          <span className="weight-fill" style={{ width: `${pct(share)}%` }} />
        </span>
        <span>{formatPercent(share)}</span>
      </div>
      {note !== undefined && <p className="weight-note">{note}</p>}
    </div>
  );
}

export type ExamHookProps = { children: ReactNode; cite?: ReactNode };

/** How the exam has asked this; used only on revision sheets. */
export function ExamHook({ children, cite }: ExamHookProps) {
  return (
    <aside className="hook" aria-label="In past exams">
      <strong>In past exams</strong> {children} {cite}
    </aside>
  );
}

export type EntriesProps = {
  caption: string;
  lines: readonly { side: "dr" | "cr"; account: string; amount?: string | null }[];
  narration?: string | null;
  cite?: ReactNode;
};

/** A journal entry in the ledger's own form: debits at the margin, credits indented ("To"). */
export function Entries({ caption, lines, narration, cite }: EntriesProps) {
  return (
    <div className="entries">
      <div className="table-wrap" role="region" aria-label={caption} tabIndex={0}>
        <table>
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr>
              <th scope="col">Particulars</th>
              <th scope="col" data-align="end">
                Dr
              </th>
              <th scope="col" data-align="end">
                Cr
              </th>
            </tr>
          </thead>
          <tbody>
            {lines.map((line, i) => (
              <tr key={i} data-side={line.side}>
                <td className={line.side === "cr" ? "entries-cr" : undefined}>
                  {line.side === "cr" ? "To " : ""}
                  {line.account}
                </td>
                <td data-align="end">{line.side === "dr" ? (line.amount ?? "") : ""}</td>
                <td data-align="end">{line.side === "cr" ? (line.amount ?? "") : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {(narration || cite) && (
        <p className="entries-narration">
          {narration ? <>({richText(narration)}) </> : null}
          {cite}
        </p>
      )}
    </div>
  );
}

type CalloutProps = { children: ReactNode; cite?: ReactNode };

export type KeyIdeaProps = CalloutProps;

/** The one thing to remember about a topic. */
export function KeyIdea({ children, cite }: KeyIdeaProps) {
  return (
    <aside className="callout callout-idea" aria-label="Key idea">
      {children} {cite}
    </aside>
  );
}

export type PitfallProps = CalloutProps;

/** A common mistake, often the one the examiner's comments name. */
export function Pitfall({ children, cite }: PitfallProps) {
  return (
    <aside className="callout callout-pitfall" aria-label="Common mistake">
      <strong>Common mistake</strong> {children} {cite}
    </aside>
  );
}

export type MemoryAidProps = {
  form: "mnemonic" | "analogy";
  children: ReactNode;
  /** Where the aid applies, e.g. "For: Key terms". */
  encodes?: ReactNode;
};

/** A mnemonic or an analogy. It is not in the source, so it is always labelled "Memory aid". */
export function MemoryAid({ form, children, encodes }: MemoryAidProps) {
  return (
    <aside className="callout callout-aid" aria-label="Memory aid">
      <strong>
        Memory aid <span className="callout-form">({form})</span>
      </strong>{" "}
      {children} {encodes}
    </aside>
  );
}

export type PrintedProps = {
  /** What the source prints. */
  printed: ReactNode;
  /** What the standard form is. */
  standard: ReactNode;
  cite?: ReactNode;
};

/** A place where the printed source differs from the standard form. */
export function Printed({ printed, standard, cite }: PrintedProps) {
  return (
    <aside className="callout callout-printed" aria-label="Printed differently from the standard">
      <p>
        <strong>As printed.</strong> {printed}
      </p>
      <p>
        <strong>Standard form.</strong> {standard} {cite}
      </p>
    </aside>
  );
}

export type ExamStripProps = {
  /** Attempts that asked it, and attempts held for the paper. */
  attempts: number;
  ofAttempts: number;
  marks: string | number;
  /** Newest first. `href` opens the question beside its source page. */
  questions: readonly {
    key: string | number;
    label: string;
    attempt: string;
    marks: string;
    href: string;
  }[];
  /** Names what was asked, e.g. "this unit" or "section 2". */
  scope?: string;
};

/** How often a unit or section was examined, with each question linked. */
export function ExamStrip({
  attempts,
  ofAttempts,
  marks,
  questions,
  scope = "this unit",
}: ExamStripProps) {
  if (attempts === 0 && questions.length === 0) {
    return (
      <p className="exam-strip">
        <strong>Not asked</strong> in the {ofAttempts} attempts held for the paper ({scope}).
      </p>
    );
  }
  return (
    <div className="exam-strip">
      <p>
        <strong>
          Asked in {attempts} of {ofAttempts} attempts
        </strong>
        , {marks} marks ({scope}).
      </p>
      <ul className="exam-strip-questions" aria-label={`Questions that asked ${scope}`}>
        {questions.map((q) => (
          <li key={q.key}>
            <TextLink to={q.href}>
              {q.label}, {q.attempt}
            </TextLink>{" "}
            <span className="text-secondary">{q.marks} marks</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export type ExaminerSaidProps = {
  /** ICAI's words, verbatim. */
  text: string;
  /** "Q1(a), May 2025". */
  source: string;
  href?: string;
};

/** An examiner's comment, quoted exactly as ICAI printed it, linked to its question. */
export function ExaminerSaid({ text, source, href }: ExaminerSaidProps) {
  return (
    <figure className="examiner">
      <blockquote>{text}</blockquote>
      <figcaption>
        Examiner said, {href ? <TextLink to={href}>{source}</TextLink> : source}
      </figcaption>
    </figure>
  );
}
