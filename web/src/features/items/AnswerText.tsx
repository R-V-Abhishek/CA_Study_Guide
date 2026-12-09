import { useMemo, useState } from "react";
import { Button } from "../../ui";
import { answerBlocks, isFigure } from "./answerLayout";

export type AnswerTextProps = {
  /** Extracted question or answer text, as the API serves it. */
  text: string;
  /** Accessible name of the region, e.g. "Answer" or "Question". */
  label: string;
};

/**
 * Extracted text laid out by `answerBlocks` (F12-2 (c)), in the reading face, with a
 * "Show as printed" toggle for the verbatim lines. Owned by F1 lane A.
 */
export function AnswerText({ text, label }: AnswerTextProps) {
  const [printed, setPrinted] = useState(false);
  const blocks = useMemo(() => answerBlocks(text), [text]);
  return (
    <section className="reading" aria-label={label}>
      {printed ? (
        <p className="answer-printed">{text}</p>
      ) : (
        blocks.map((block, i) =>
          block.type === "paragraph" ? (
            <p key={i}>{block.text}</p>
          ) : (
            <table key={i} className="answer-table">
              <tbody>
                {block.rows.map((row, r) => (
                  <tr key={r}>
                    {row.cells.map((cell, c) => (
                      <td key={c} className={c > 0 && isFigure(cell) ? "figure" : undefined}>
                        {cell}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          ),
        )
      )}
      <Button variant="quiet" size="sm" aria-pressed={printed} onClick={() => setPrinted(!printed)}>
        Show as printed
      </Button>
    </section>
  );
}
