import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api, unwrap, type Schemas } from "../../api/client";
import { keys } from "../../api/keys";
import { useCursorList } from "../../api/useCursorList";
import { formatNumber, formatShortDate } from "../../lib/format";
import { mockHref, practiceHref } from "../../lib/links";
import {
  Button,
  Columns,
  EmptyState,
  Page,
  Panel,
  ProblemMessage,
  Skeleton,
  Table,
  TextLink,
} from "../../ui";
import { attemptLabel, categoryLabel, QUESTION_CATEGORIES } from "../practice/practiceLogic";
import { mockTitle } from "./mockLogic";
import { TimedPapers } from "./TimedPapers";

type DocumentSummary = Schemas["DocumentSummary"];
type MockSummary = Schemas["MockSummary"];

function Untimed() {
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
    <Panel title="Papers without a timed version">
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
  return `${formatNumber(mock.score)}${max}`;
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
    <Panel title="Your results">
      {list.error !== null && list.error !== undefined ? (
        <ProblemMessage error={list.error} onRetry={list.refetch} />
      ) : list.isPending ? (
        <Skeleton label="Loading your mocks" variant="rows" />
      ) : list.items.length === 0 ? (
        <EmptyState title="No results yet">
          Take a timed paper and its score appears here.
        </EmptyState>
      ) : (
        <>
          <ul className="chapter-list" aria-label="Your results">
            {[...open, ...finished].map((mock) => {
              const title = mockTitle(mock);
              const running = isOpen(mock);
              return (
                <li key={mock.id}>
                  {running || mock.document !== null ? (
                    <Link
                      className="row-link chapter-list-title"
                      to={mockHref(mock.id)}
                      aria-label={running ? `Resume ${title}` : `View result, ${title}`}
                    >
                      {title}
                    </Link>
                  ) : (
                    <span className="chapter-list-title">{title}</span>
                  )}
                  <span className="chapter-list-paper">
                    {running ? "still open" : scoreText(mock)}
                  </span>
                  <span className="chapter-list-pages">{formatShortDate(mock.started_at)}</span>
                </li>
              );
            })}
          </ul>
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

/** `/mocks`: take a timed paper, resume an open one, and every result. */
export default function MocksHome() {
  const [untimed, setUntimed] = useState(false);
  return (
    <Page title="Timed papers" actions={<Link to="/practice">Practice</Link>}>
      <Columns
        wide="end"
        start={<History />}
        end={
          <>
            <TimedPapers />
            <p>
              <Button
                size="sm"
                variant="quiet"
                aria-expanded={untimed}
                onClick={() => setUntimed(!untimed)}
              >
                {untimed ? "Hide papers without a timed version" : "Papers without a timed version"}
              </Button>
            </p>
            {untimed && <Untimed />}
          </>
        }
      />
    </Page>
  );
}
