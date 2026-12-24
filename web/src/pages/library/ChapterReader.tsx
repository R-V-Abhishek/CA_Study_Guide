import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api, invalidate, unwrap } from "../../api/client";
import { STALE_AFTER } from "../../api/keys";
import { SourcePage } from "../../features";
import { displayTitle } from "../../lib/format";
import { Button, EmptyState, ProblemMessage, useToast } from "../../ui";
import { nextPass, spread, type TreeNode, type PassNo } from "./chapterModel";

function markLabel(pass: PassNo): string {
  return pass === 1 ? "Mark as read" : `Mark revision ${pass - 1} as done`;
}

function useMarkTopic(node: TreeNode, today: string) {
  const toast = useToast();
  const undo = useMutation({
    mutationFn: async (pass: PassNo) => {
      const query = { concept_id: node.id, pass_no: pass };
      const preview = await unwrap(api.DELETE("/api/study/marks", { params: { query } }));
      return unwrap(
        api.DELETE("/api/study/marks", {
          params: { query: { ...query, confirm: preview.confirm } },
        }),
      );
    },
    onSuccess: () => invalidate(STALE_AFTER.study),
    onError: () => toast.show({ message: "Could not undo the mark. Try again.", tone: "error" }),
  });
  return useMutation({
    mutationFn: (pass: PassNo) =>
      unwrap(
        api.POST("/api/study/marks", {
          body: { concept_id: node.id, pass_no: pass, day: today, apply: true },
        }),
      ),
    onSuccess: (_result, pass) => {
      toast.show({
        message: `Marked ${displayTitle(node.title)}`,
        action: { label: "Undo", onClick: () => undo.mutate(pass) },
      });
      return invalidate(STALE_AFTER.study);
    },
  });
}

/** A topic's ICAI pages, two at a time, and the one thing to do after reading them. */
export function ChapterReader({
  topic,
  today,
  onNext,
}: {
  topic: TreeNode;
  today: string;
  /** Opens the following topic; undefined on the last one. */
  onNext: (() => void) | undefined;
}) {
  const first = topic.page_start ?? 1;
  const last = topic.page_end ?? first;
  const [page, setPage] = useState(first);
  const mark = useMarkTopic(topic, today);
  const title = displayTitle(topic.title);
  const pass = nextPass(topic);
  if (topic.document_id === null || topic.page_start === null)
    return (
      <EmptyState title="No study-material pages for this topic">
        Its questions are under Questions.
      </EmptyState>
    );
  const documentId = topic.document_id;
  const pages = spread(topic, page);
  const total = last - first + 1;
  const at = pages.map((n) => n - first + 1).join(" and ");
  return (
    <section aria-label={`Pages of ${title}`}>
      <div className="reader-pages" data-count={pages.length}>
        {pages.map((n) => (
          <SourcePage
            key={n}
            documentId={documentId}
            page={n}
            pageCount={last}
            label={`Page ${n - first + 1} of ${title}`}
          />
        ))}
      </div>
      {mark.isError && <ProblemMessage error={mark.error} />}
      <div className="reader-bar">
        <div className="reader-turn">
          <Button size="sm" disabled={page <= first} onClick={() => setPage(page - 2)}>
            Previous
          </Button>
          <Button
            size="sm"
            disabled={pages[pages.length - 1]! >= last}
            onClick={() => setPage(page + 2)}
          >
            Next
          </Button>
          <span aria-live="polite">
            {pages.length === 1 ? "Page" : "Pages"} {at} of {total}
          </span>
        </div>
        {mark.isSuccess && onNext ? (
          <Button variant="primary" onClick={onNext}>
            Next topic
          </Button>
        ) : (
          pass !== null && (
            <Button
              variant="primary"
              busy={mark.isPending}
              disabled={mark.isSuccess}
              onClick={() => mark.mutate(pass)}
            >
              {markLabel(pass)}
            </Button>
          )
        )}
      </div>
    </section>
  );
}
