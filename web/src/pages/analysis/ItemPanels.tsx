/** Item panels for practice and the reader: "asked in exam" links and examiner's comments. */
import { Link } from "react-router";
import type { Schemas } from "../../api/client";
import { itemHref } from "../../lib/links";
import { MarginRow, Panel, ProblemMessage } from "../../ui";
import { isNotBuilt, examQuestionLabel } from "./analysisLogic";
import { CommentRow } from "./Comments";
import { useExamLinks, useItemComments } from "./queries";

type ExamLink = Schemas["ExamLink"];
type ExamLinks = Schemas["ExamLinks"];
type ExaminerComments = Schemas["ExaminerComments"];

function linkLabel(link: ExamLink): string {
  return examQuestionLabel(link.document.attempt, link.number);
}

/** The links panel's body; exported for tests. Renders nothing when there are no links. */
export function ExamLinksView({ data }: { data: ExamLinks }) {
  const asked = data.links.filter((l) => l.kind === "asked_in_exam");
  const repeats = data.links.filter((l) => l.kind === "repeat_of");
  const similar = data.links.filter((l) => l.kind === "similar");
  if (data.links.length === 0) return null;
  return (
    <Panel title="Exam history">
      {asked.map((link) => (
        <MarginRow key={`a-${link.item_id}`} note="asked in exam">
          <span className="badge badge-exam">Asked in exam: {linkLabel(link)}</span>{" "}
          <Link to={itemHref(link.item_id)}>Open that question</Link>
        </MarginRow>
      ))}
      {repeats.map((link) => (
        <MarginRow key={`r-${link.item_id}`} note="repeat">
          <span className="badge badge-exam">Repeat of: {linkLabel(link)}</span>{" "}
          <Link to={itemHref(link.item_id)}>Open that question</Link>
        </MarginRow>
      ))}
      {similar.length > 0 && (
        <MarginRow note="similar">
          <p className="text-secondary">
            Similar:{" "}
            {similar.map((link, i) => (
              <span key={link.item_id}>
                {i > 0 && ", "}
                <Link to={itemHref(link.item_id)}>{linkLabel(link)}</Link>
              </span>
            ))}
          </p>
        </MarginRow>
      )}
    </Panel>
  );
}

/** The comments panel's body; exported for tests. Renders nothing when there are none. */
export function ExaminerCommentsView({ data }: { data: ExaminerComments }) {
  if (data.comments.length === 0) return null;
  return (
    <Panel title="Examiner's comments" aside="ICAI's own words">
      {data.comments.map((comment) => (
        <CommentRow key={comment.id} comment={comment} />
      ))}
    </Panel>
  );
}

/** Quiet when the analysis is not built or has nothing; a real failure is shown. */
export function ExamLinksPanel({ itemId }: { itemId: number }) {
  const query = useExamLinks(itemId);
  if (query.isPending || isNotBuilt(query.error)) return null;
  if (query.isError) return <ProblemMessage error={query.error} />;
  return <ExamLinksView data={query.data} />;
}

export function ExaminerCommentsPanel({ itemId }: { itemId: number }) {
  const query = useItemComments(itemId);
  if (query.isPending || isNotBuilt(query.error)) return null;
  if (query.isError) return <ProblemMessage error={query.error} />;
  return <ExaminerCommentsView data={query.data} />;
}

/** Both panels, for an item page. */
export function ExamPanels({ itemId }: { itemId: number }) {
  return (
    <>
      <ExamLinksPanel itemId={itemId} />
      <ExaminerCommentsPanel itemId={itemId} />
    </>
  );
}
