import { Link } from "react-router";
import type { Schemas } from "../../api/client";
import { itemHref, sourcePageHref } from "../../lib/links";
import { MarginRow } from "../../ui";
import { attemptLabel, examQuestionLabel } from "./analysisLogic";

type Comment = Schemas["ExaminerCommentOut"];

/** "May 2025 Q3", or "May 2025 paper" for a comment on the paper as a whole. */
export function commentWhere(comment: Comment): string {
  return comment.number
    ? examQuestionLabel(comment.attempt, comment.number)
    : `${attemptLabel(comment.attempt)} paper`;
}

/** ICAI's text, its topic phrase, the question it was shown through, and its source page. */
export function CommentBody({ comment }: { comment: Comment }) {
  return (
    <>
      <blockquote className="examiner-comment">{comment.text}</blockquote>
      <p className="examiner-comment-meta text-secondary">
        {comment.topic_phrase && <>{comment.topic_phrase}. </>}
        {comment.via_item_id !== null && (
          <>
            Shown through the exam question it reproduces:{" "}
            <Link to={itemHref(comment.via_item_id)}>{commentWhere(comment)}</Link>.{" "}
          </>
        )}
        <Link to={sourcePageHref(comment.pages.document_id, comment.pages.start)}>
          Source page {comment.pages.start}
        </Link>
      </p>
    </>
  );
}

/** A comment as a margin row (inside a Panel): the attempt and question in the margin. */
export function CommentRow({ comment }: { comment: Comment }) {
  return (
    <MarginRow note={commentWhere(comment)}>
      <CommentBody comment={comment} />
    </MarginRow>
  );
}
