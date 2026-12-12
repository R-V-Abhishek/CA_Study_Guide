import { useMutation } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { api, invalidate, unwrap, type Schemas } from "../../api/client";
import { keys, STALE_AFTER } from "../../api/keys";
import { useCursorList } from "../../api/useCursorList";
import { formatNumber, formatShortDate } from "../../lib/format";
import { mockHref, practiceHref } from "../../lib/links";
import {
  Button,
  Dialog,
  EmptyState,
  MarginRow,
  Page,
  Panel,
  ProblemMessage,
  SelectField,
  Skeleton,
  Table,
  TextField,
  TextLink,
} from "../../ui";
import { attemptLabel, categoryLabel, QUESTION_CATEGORIES } from "../practice/practiceLogic";
import { minutesToSeconds, mockTitle } from "./mockLogic";

type DocumentSummary = Schemas["DocumentSummary"];
type MockSummary = Schemas["MockSummary"];

const PAPER_FILTER = [
  { value: "", label: "All papers" },
  ...[1, 2, 3, 4, 5, 6].map((n) => ({ value: String(n), label: `Paper ${n}` })),
];

function StartDialog({ doc, onClose }: { doc: DocumentSummary | null; onClose: () => void }) {
  const navigate = useNavigate();
  const [minutes, setMinutes] = useState("");
  const [error, setError] = useState<string | undefined>(undefined);
  const start = useMutation({
    mutationFn: (limit: number | null) =>
      unwrap(api.POST("/api/mocks", { body: { document_id: doc?.id ?? 0, time_limit_s: limit } })),
    onSuccess: (mock) => {
      void invalidate(STALE_AFTER.attempt);
      void navigate(mockHref(mock.id));
    },
  });
  const submit = () => {
    const seconds = minutesToSeconds(minutes);
    if (Number.isNaN(seconds)) {
      setError("Enter a number of minutes above zero, or leave it empty.");
      return;
    }
    setError(undefined);
    start.mutate(seconds);
  };
  return (
    <Dialog
      open={doc !== null}
      title={doc ? `Start a mock: ${doc.title}` : "Start a mock"}
      onClose={onClose}
      description="The clock starts as soon as you start. Answers are saved as you go, and you can come back to a running mock."
      actions={
        <>
          <Button variant="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form="start-mock" busy={start.isPending}>
            Start mock
          </Button>
        </>
      }
    >
      <form
        id="start-mock"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <TextField
          label="Time limit (minutes)"
          name="time_limit_minutes"
          type="number"
          step="any"
          inputMode="decimal"
          value={minutes}
          error={error}
          hint="Leave empty for the paper's usual limit, which is about 1 minute 48 seconds a mark."
          onChange={setMinutes}
        />
      </form>
      {start.isError && <ProblemMessage error={start.error} />}
    </Dialog>
  );
}

function Mockable() {
  const [paper, setPaper] = useState("");
  const [starting, setStarting] = useState<DocumentSummary | null>(null);
  const list = useCursorList<DocumentSummary>(
    keys.documents({ mockable: true, paper: paper ? Number(paper) : undefined }),
    (cursor) =>
      unwrap(
        api.GET("/api/documents", {
          params: {
            query: {
              mockable: true,
              paper: paper ? Number(paper) : null,
              cursor: cursor ?? null,
              limit: 200,
            },
          },
        }),
      ),
  );
  return (
    <Panel title="Start a mock" aside="Papers whose marks add up">
      <div className="grid max-w-md gap-4">
        <SelectField
          label="Paper"
          name="paper"
          value={paper}
          options={PAPER_FILTER}
          onChange={setPaper}
        />
      </div>
      {list.error !== null && list.error !== undefined ? (
        <ProblemMessage error={list.error} onRetry={list.refetch} />
      ) : list.isPending ? (
        <Skeleton label="Loading mockable papers" variant="rows" />
      ) : list.items.length === 0 ? (
        <EmptyState title="No papers can be run as a mock here" />
      ) : (
        <>
          <Table
            caption="Papers you can start as a mock"
            captionHidden
            columns={[
              { key: "paper", header: "Paper" },
              { key: "attempt", header: "Attempt" },
              { key: "start", header: "Start" },
            ]}
            rows={list.items.map((doc) => ({
              key: doc.id,
              cells: {
                paper: doc.title,
                attempt: doc.attempt ? attemptLabel(doc.attempt) : "",
                start: (
                  <Button
                    size="sm"
                    aria-label={`Start mock, ${doc.title}`}
                    onClick={() => setStarting(doc)}
                  >
                    Start mock
                  </Button>
                ),
              },
            }))}
          />
          {list.hasMore && (
            <div>
              <Button onClick={list.loadMore} busy={list.isFetchingMore}>
                Show more papers
              </Button>
            </div>
          )}
        </>
      )}
      <StartDialog key={starting?.id ?? 0} doc={starting} onClose={() => setStarting(null)} />
    </Panel>
  );
}

function Unmockable() {
  const list = useCursorList<DocumentSummary>(keys.documents({ mockable: false }), (cursor) =>
    unwrap(
      api.GET("/api/documents", {
        params: { query: { mockable: false, cursor: cursor ?? null, limit: 200 } },
      }),
    ),
  );
  // The filter is client-side, so read every page.
  useEffect(() => {
    if (list.hasMore && !list.isFetchingMore) list.loadMore();
  }, [list]);
  const papers = list.items.filter((doc) => QUESTION_CATEGORIES.has(doc.category));
  return (
    <Panel
      title="Papers that cannot be a mock"
      aside={list.isPending ? undefined : `${papers.length}`}
    >
      <p>
        The questions of these papers do not add up to the paper&apos;s total marks, so a mock score
        would be wrong. You can still practise them question by question.
      </p>
      {list.error !== null && list.error !== undefined ? (
        <ProblemMessage error={list.error} onRetry={list.refetch} />
      ) : list.isPending || list.hasMore ? (
        <Skeleton label="Loading papers" variant="rows" />
      ) : papers.length === 0 ? (
        <EmptyState title="Every question paper can be a mock" />
      ) : (
        <Table
          caption="Papers that cannot be a mock"
          captionHidden
          columns={[
            { key: "paper", header: "Paper" },
            { key: "kind", header: "Kind" },
            { key: "attempt", header: "Attempt" },
            { key: "practise", header: "Practise" },
          ]}
          rows={papers.map((doc) => ({
            key: doc.id,
            cells: {
              paper: doc.title,
              kind: categoryLabel(doc.category),
              attempt: doc.attempt ? attemptLabel(doc.attempt) : "",
              practise: (
                <TextLink to={practiceHref({ document: doc.id })} quiet>
                  <span aria-hidden="true">Practise</span>
                  <span className="sr-only">Practise {doc.title}</span>
                </TextLink>
              ),
            },
          }))}
        />
      )}
    </Panel>
  );
}

function scoreText(mock: MockSummary): string {
  if (mock.score === null) return "no score";
  const max = mock.max_marks === null ? "" : ` / ${formatNumber(mock.max_marks)}`;
  return `${formatNumber(mock.score)}${max} marks`;
}

function History() {
  const list = useCursorList<MockSummary>(keys.mocks(), (cursor) =>
    unwrap(api.GET("/api/mocks", { params: { query: { cursor: cursor ?? null, limit: 50 } } })),
  );
  // An imported v1 mock is a finished score, never something to resume.
  const isOpen = (m: (typeof list.items)[number]) => m.finished_at === null && m.imported === null;
  const open = list.items.filter(isOpen);
  const finished = list.items.filter((m) => !isOpen(m));
  return (
    <Panel title="Your mocks">
      {list.error !== null && list.error !== undefined ? (
        <ProblemMessage error={list.error} onRetry={list.refetch} />
      ) : list.isPending ? (
        <Skeleton label="Loading your mocks" variant="rows" />
      ) : list.items.length === 0 ? (
        <EmptyState title="No mocks yet">Start one from the list above.</EmptyState>
      ) : (
        <>
          {[...open, ...finished].map((mock) => {
            const title = mockTitle(mock);
            return (
              <MarginRow key={mock.id} note={formatShortDate(mock.started_at)}>
                <div className="flex flex-wrap items-baseline gap-x-3">
                  <span>{title}</span>
                  {isOpen(mock) ? (
                    <>
                      <span className="text-secondary">(still open)</span>
                      <Link to={mockHref(mock.id)} aria-label={`Resume ${title}`}>
                        Resume
                      </Link>
                    </>
                  ) : (
                    <>
                      <span className="text-secondary">({scoreText(mock)})</span>
                      {mock.document !== null && (
                        <>
                          <Link to={mockHref(mock.id)} aria-label={`View result, ${title}`}>
                            View result
                          </Link>
                        </>
                      )}
                    </>
                  )}
                </div>
              </MarginRow>
            );
          })}
          {list.hasMore && (
            <div>
              <Button onClick={list.loadMore} busy={list.isFetchingMore}>
                Show older mocks
              </Button>
            </div>
          )}
        </>
      )}
    </Panel>
  );
}

/** `/mocks`: start a timed mock, resume an open one, and the history. */
export default function MocksHome() {
  return (
    <Page
      title="Mocks"
      context="A timed paper under exam conditions, scored with your own grades for the written answers."
    >
      <History />
      <Mockable />
      <Unmockable />
    </Page>
  );
}
