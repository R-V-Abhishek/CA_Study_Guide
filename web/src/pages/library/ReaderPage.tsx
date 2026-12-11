import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { api, invalidate, unwrap, type Schemas } from "../../api/client";
import { keys, STALE_AFTER } from "../../api/keys";
import { AnswerText, ConceptPicker, ItemView, itemLabel, NO_ANSWER } from "../../features";
import { conceptHref, documentHref, itemHref, sourcePageHref } from "../../lib/links";
import {
  Button,
  EmptyState,
  MarginRow,
  Page,
  Panel,
  ProblemMessage,
  Skeleton,
  useToast,
} from "../../ui";
import { LinksList } from "./LinksList";
import { Notes } from "./Notes";
import { TextAreaField } from "./TextAreaField";
import { useTagItem } from "./useTagItem";

type ItemDetail = Schemas["ItemDetail"];
type Tag = Schemas["TagOut"];

const METHODS: Record<Tag["method"], string> = {
  source: "from its source section",
  citation: "by a cited section",
  lexical: "by matching words",
  manual: "by you",
};

function describeEvidence(evidence: Tag["evidence"]): string {
  return Object.entries(evidence)
    .map(
      ([key, value]) =>
        `${key.replace(/_/g, " ")}: ${typeof value === "string" ? value : JSON.stringify(value)}`,
    )
    .join("; ");
}

function TagsPanel({ item }: { item: ItemDetail }) {
  const tag = useTagItem();
  return (
    <Panel title="Filed under">
      {item.tags.length === 0 && <EmptyState title="Not filed under any concept" />}
      {item.tags.map((t) => (
        <MarginRow key={t.concept.id} note={t.concept.path}>
          <Link to={conceptHref(t.concept.id)}>{t.concept.title}</Link>
          {t.primary && " (main)"}
          <span className="item-row-concept"> {METHODS[t.method]}</span>
          {Object.keys(t.evidence).length > 0 && (
            <p className="evidence">Evidence: {describeEvidence(t.evidence)}</p>
          )}
        </MarginRow>
      ))}
      {item.tag_note && <p className="item-row-concept">{item.tag_note}</p>}
      <ConceptPicker
        label="File under another concept"
        paper={item.document.paper ?? undefined}
        busy={tag.isPending}
        onPick={(concept) => tag.mutate({ itemId: item.id, conceptId: concept.id })}
      />
    </Panel>
  );
}

function FlagPanel({ item }: { item: ItemDetail }) {
  const toast = useToast();
  const [reason, setReason] = useState("");
  const flag = useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/items/{item_id}/flags", {
          params: { path: { item_id: item.id } },
          body: { reason: reason.trim() },
        }),
      ),
    onSuccess: async () => {
      setReason("");
      await invalidate(STALE_AFTER.content);
      toast.show({ message: "Flag raised" });
    },
  });
  return (
    <Panel
      title="Flag a problem"
      aside={
        item.open_flags > 0
          ? `${item.open_flags} open ${item.open_flags === 1 ? "flag" : "flags"}`
          : undefined
      }
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (reason.trim()) flag.mutate();
        }}
      >
        <TextAreaField
          label="What is wrong with this item?"
          name="reason"
          value={reason}
          onChange={setReason}
        />
        {flag.error && <ProblemMessage error={flag.error} />}
        <div className="row-actions">
          <Button type="submit" busy={flag.isPending} disabled={!reason.trim()}>
            Raise flag
          </Button>
        </div>
      </form>
    </Panel>
  );
}

/** The answer under its own subheading, so the question and the answer read as two things. */
function AnswerSection({ item }: { item: ItemDetail }) {
  return (
    <>
      <h3 className="answer-heading">Answer</h3>
      {item.kind === "mcq" && item.mcq_key ? (
        <p>Correct option: {item.mcq_key}</p>
      ) : item.answer_text ? (
        <AnswerText text={item.answer_text} label="Answer" />
      ) : (
        <p role="note">
          {item.answer_pages
            ? `The answer is on page ${item.answer_pages.start} of its source.`
            : NO_ANSWER}
        </p>
      )}
    </>
  );
}

export function ReaderPage() {
  const id = Number(useParams().id);
  const valid = Number.isInteger(id);
  const item = useQuery({
    queryKey: keys.item(id),
    // openapi-fetch widens the generated bbox tuple to number[]; the schema type is the truth.
    queryFn: async () =>
      (await unwrap(
        api.GET("/api/items/{item_id}", { params: { path: { item_id: id } } }),
      )) as ItemDetail,
    enabled: valid,
  });
  const docId = item.data?.document.id;
  const doc = useQuery({
    queryKey: keys.document(docId ?? 0),
    queryFn: () =>
      unwrap(
        api.GET("/api/documents/{document_id}", { params: { path: { document_id: docId ?? 0 } } }),
      ),
    enabled: docId !== undefined,
  });
  // The page being looked at; reset when the item changes.
  const [shown, setShown] = useState<{ item: number; page: number } | null>(null);
  // "Larger page": the source column takes 60% instead of about 45%.
  const [larger, setLarger] = useState(false);

  if (!valid)
    return (
      <Page title="Library">
        <EmptyState title="Not an item address" />
      </Page>
    );
  if (item.isPending)
    return (
      <Page title="Library">
        <Skeleton label="Loading item" variant="rows" />
      </Page>
    );
  if (item.isError)
    return (
      <Page title="Library">
        <ProblemMessage error={item.error} onRetry={() => void item.refetch()} />
      </Page>
    );
  const it = item.data;
  const pageCount = doc.data?.page_count;
  const page = shown?.item === it.id ? shown.page : it.pages.start;
  const go = (n: number) => setShown({ item: it.id, page: n });
  const concept = it.primary_concept;
  return (
    <Page
      title={itemLabel(it.kind, it.number)}
      margin={it.marks !== null ? `${it.marks} marks` : undefined}
      context={
        <>
          <Link to={documentHref(it.document.id)}>{it.document.title}</Link>
          {concept && (
            <>
              {", filed under "}
              <Link to={conceptHref(concept.id)}>{concept.title}</Link>
            </>
          )}
        </>
      }
      actions={
        it.parent_item_id !== null ? (
          <Link to={itemHref(it.parent_item_id)}>Whole question</Link>
        ) : undefined
      }
    >
      <nav className="page-nav" aria-label="Source page navigation">
        <Button size="sm" disabled={page <= 1} onClick={() => go(page - 1)}>
          Previous page
        </Button>
        <span className="page-nav-where">
          Page {page}
          {pageCount !== undefined && ` of ${pageCount}`}
        </span>
        <Button
          size="sm"
          disabled={pageCount === undefined || page >= pageCount}
          onClick={() => go(page + 1)}
        >
          Next page
        </Button>
        <Link to={sourcePageHref(it.document.id, page)}>Open this page on its own</Link>
        <Button size="sm" aria-pressed={larger} onClick={() => setLarger(!larger)}>
          Larger page
        </Button>
      </nav>
      <div className="reader" data-larger={larger}>
        <ItemView
          item={it}
          showAnswer={false}
          actions={<AnswerSection item={it} />}
          page={page}
          pageCount={pageCount}
        />
      </div>
      {it.children.length > 0 && (
        <Panel title="Parts">
          {it.children.map((child) => (
            <MarginRow
              key={child.id}
              note={child.marks !== null ? `${child.marks} marks` : undefined}
            >
              <Link to={itemHref(child.id)}>Part {child.number}</Link>
              <p className="item-row-excerpt">{child.excerpt}</p>
            </MarginRow>
          ))}
        </Panel>
      )}
      <TagsPanel item={it} />
      {it.links.length > 0 && (
        <Panel title="Corrigenda and updates">
          <LinksList links={it.links} />
        </Panel>
      )}
      <FlagPanel item={it} />
      <Panel title="Your notes">
        <Notes target={{ item: it.id }} />
      </Panel>
    </Page>
  );
}
