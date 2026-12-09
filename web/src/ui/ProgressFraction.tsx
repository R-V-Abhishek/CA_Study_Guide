export type ProgressFractionProps = {
  done: number;
  total: number;
  /** What is counted, for the accessible name, e.g. "topics". Default "done". */
  unit?: string;
};

/** `7/12`; a complete fraction (`13/13`) gets the accountant's double rule. */
export function ProgressFraction({ done, total, unit }: ProgressFractionProps) {
  const complete = total > 0 && done >= total;
  return (
    <span
      role="img"
      className={complete ? "fraction fraction-complete" : "fraction"}
      aria-label={`${done} of ${total} ${unit ?? "done"}`}
    >
      {done}/{total}
    </span>
  );
}
