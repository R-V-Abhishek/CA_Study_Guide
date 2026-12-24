import { useMutation } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { api, invalidate, unwrap, type Schemas } from "../../api/client";
import { keys, STALE_AFTER } from "../../api/keys";
import { useCursorList } from "../../api/useCursorList";
import { mockHref } from "../../lib/links";
import { Button, Dialog, EmptyState, ProblemMessage, Skeleton, TextField } from "../../ui";
import { minutesToSeconds } from "./mockLogic";
import { PAPER_SHORT } from "../../lib/papers";
import { paperGrid } from "./paperGrid";

type DocumentSummary = Schemas["DocumentSummary"];

const PAPERS = [1, 2, 3, 4, 5, 6] as const;
/** Attempts shown before "Show earlier attempts". */
const ATTEMPTS_SHOWN = 3;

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

/** Every paper that can be taken against the clock: attempts down, papers across. */
export function TimedPapers() {
  const [all, setAll] = useState(false);
  const [starting, setStarting] = useState<DocumentSummary | null>(null);
  const list = useCursorList<DocumentSummary>(keys.documents({ mockable: true }), (cursor) =>
    unwrap(
      api.GET("/api/documents", {
        params: { query: { mockable: true, cursor: cursor ?? null, limit: 200 } },
      }),
    ),
  );
  // A grid with a page missing would show gaps that are not there, so read every page.
  useEffect(() => {
    if (list.hasMore && !list.isFetchingMore) list.loadMore();
  }, [list]);
  if (list.error !== null && list.error !== undefined)
    return <ProblemMessage error={list.error} onRetry={list.refetch} />;
  if (list.isPending || list.hasMore)
    return <Skeleton label="Loading timed papers" variant="rows" />;
  if (list.items.length === 0) return <EmptyState title="No timed papers yet" />;
  const { attempts, loose } = paperGrid(list.items);
  const shown = all ? attempts : attempts.slice(0, ATTEMPTS_SHOWN);
  return (
    <>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Timed papers">
        <table className="paper-grid">
          <caption className="sr-only">Papers you can take against the clock</caption>
          <thead>
            <tr>
              <th scope="col">
                <span className="sr-only">Attempt</span>
              </th>
              {PAPERS.map((paper) => (
                <th key={paper} scope="col">
                  <abbr title={`Paper ${paper}`}>{PAPER_SHORT[paper]}</abbr>
                </th>
              ))}
            </tr>
          </thead>
          {shown.map((attempt) => (
            <tbody key={attempt.label}>
              <tr className="paper-grid-attempt">
                <th scope="rowgroup" colSpan={7}>
                  {attempt.label}
                </th>
              </tr>
              {attempt.rows.map((row) => (
                <tr key={row.key}>
                  <th scope="row">{row.kind}</th>
                  {PAPERS.map((paper) => (
                    <td key={paper}>
                      {(row.papers.get(paper) ?? []).map((doc) => (
                        <Button
                          key={doc.id}
                          size="sm"
                          variant="quiet"
                          aria-label={`Start mock, ${doc.title}`}
                          onClick={() => setStarting(doc)}
                        >
                          Start
                        </Button>
                      ))}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          ))}
        </table>
      </div>
      {loose.length > 0 && (
        <ul className="chapter-list" aria-label="Other timed papers">
          {loose.map((doc) => (
            <li key={doc.id}>
              <span className="chapter-list-title">{doc.title}</span>
              <Button
                size="sm"
                variant="quiet"
                aria-label={`Start mock, ${doc.title}`}
                onClick={() => setStarting(doc)}
              >
                Start
              </Button>
            </li>
          ))}
        </ul>
      )}
      {attempts.length > ATTEMPTS_SHOWN && (
        <Button size="sm" variant="quiet" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? "Hide earlier attempts" : "Show earlier attempts"}
        </Button>
      )}
      <StartDialog key={starting?.id ?? 0} doc={starting} onClose={() => setStarting(null)} />
    </>
  );
}
