import type { ReactNode } from "react";

export type SplitPaneProps = {
  /** Usually the extracted text (reading styles apply). */
  start: ReactNode;
  /** Usually the rendered source page. */
  end: ReactNode;
  startLabel: string;
  endLabel: string;
};

/** Text beside its source page (F1's reader); stacks below 900 px. */
export function SplitPane({ start, end, startLabel, endLabel }: SplitPaneProps) {
  return (
    <div className="split">
      <section className="split-start" aria-label={startLabel}>
        {start}
      </section>
      <section className="split-end" aria-label={endLabel}>
        {end}
      </section>
    </div>
  );
}
