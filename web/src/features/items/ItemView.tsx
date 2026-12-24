import type { ReactNode } from "react";
import type { Schemas } from "../../api/client";
import { Badge, Button, SplitPane } from "../../ui";
import { AnswerText } from "./AnswerText";
import { itemLabel } from "./itemLabel";
import { SourcePage } from "./SourcePage";

export type ItemDetail = Schemas["ItemDetail"];

export type ItemViewProps = {
  item: ItemDetail;
  /** Whether the answer is shown. The reader passes true; practice reveals it on request. */
  showAnswer: boolean;
  /** Shows a "Show answer" button while the answer is hidden. */
  onShowAnswer?: () => void;
  /**
   * Replaces the read-only MCQ option list, e.g. practice's choice buttons. Ignored for
   * other kinds.
   */
  mcqOptions?: ReactNode;
  /** Puts an "Answer" subheading above the shown answer (the reader; F12 polish R14). */
  answerHeading?: boolean;
  /** Controls under the text: grade, flag, next. */
  actions?: ReactNode;
  /** The source page shown; defaults to the item's first page. */
  page?: number | undefined;
  /** The source document's page count, for prefetching and page navigation. */
  pageCount?: number | undefined;
  /**
   * Shows the source page beside the text (default). A running mock turns it off: the page
   * may come from the Suggested Answers, and nothing of it is fetched.
   */
  sourcePage?: boolean;
  /**
   * With `sourcePage` off, puts the options, answer and actions beside the question (U1: one
   * question at a time uses the full width).
   */
  answerBeside?: boolean;
};

/** "No answer extracted" (U2): 1,536 published questions have neither answer text nor pages. */
export const NO_ANSWER = "No answer extracted. Check the source page.";

/**
 * One item: its text (question, options, answer) beside its source page with the item's
 * blocks outlined (F1/F2 contract 4). Used by the reader (lane A) and practice and mocks
 * (lane B). Owned by F1 lane A.
 */
export function ItemView({
  item,
  showAnswer,
  onShowAnswer,
  mcqOptions,
  answerHeading = false,
  actions,
  page,
  pageCount,
  sourcePage = true,
  answerBeside = false,
}: ItemViewProps) {
  const shownPage = page ?? item.pages.start;
  const answerSource = item.answer_pages;
  const name = `${item.document.title}, question ${item.number}`;
  const question = (
    <>
      <header>
        <h2>
          {itemLabel(item.kind, item.number)}
          {item.marks !== null && <span> ({item.marks} marks)</span>}
        </h2>
        {item.outdated && <Badge kind="outdated" />}
        {item.outdated && item.outdated_reason && (
          <p className="outdated-reason">{item.outdated_reason}</p>
        )}
      </header>
      <AnswerText text={item.question_text} label="Question" />
    </>
  );
  const response = (
    <>
      {item.kind === "mcq" &&
        (mcqOptions ?? (
          <ol type="A" aria-label="Options">
            {(item.mcq_options ?? []).map((option, i) => (
              <li
                key={option}
                className={showAnswer && item.mcq_key === "ABCDEFGH"[i] ? "option-key" : undefined}
              >
                {option}
              </li>
            ))}
          </ol>
        ))}
      {showAnswer && answerHeading && <h3 className="answer-heading">Answer</h3>}
      {showAnswer ? (
        item.kind === "mcq" && item.mcq_key ? (
          // Interactive options mark the key themselves, and the session states the verdict.
          mcqOptions === undefined && <p>Correct option: {item.mcq_key}</p>
        ) : item.answer_text ? (
          <AnswerText text={item.answer_text} label="Answer" />
        ) : (
          <p role="note">
            {answerSource
              ? `The answer is on page ${answerSource.start} of its source.`
              : NO_ANSWER}
          </p>
        )
      ) : (
        onShowAnswer && <Button onClick={onShowAnswer}>Show answer</Button>
      )}
      {actions}
    </>
  );
  if (!sourcePage && answerBeside)
    return (
      <article className="item-text" aria-label={name}>
        <SplitPane
          startLabel="Question text"
          endLabel="Your answer"
          start={question}
          end={response}
        />
      </article>
    );
  const text = (
    <article className="item-text" aria-label={name}>
      {question}
      {response}
    </article>
  );
  if (!sourcePage) return text;
  return (
    <SplitPane
      startLabel="Extracted text"
      endLabel="Source page"
      start={text}
      end={
        <SourcePage
          documentId={item.document.id}
          page={shownPage}
          pageCount={pageCount}
          highlights={item.blocks}
          label={`Source page ${shownPage} of ${item.document.title}`}
        />
      }
    />
  );
}
