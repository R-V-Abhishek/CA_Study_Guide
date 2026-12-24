import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { ApiProblem, api, invalidate, queryClient, unwrap, type Schemas } from "../../api/client";
import { keys, STALE_AFTER } from "../../api/keys";
import { ItemView } from "../../features";
import { formatDateTime, formatNumber } from "../../lib/format";
import { itemHref } from "../../lib/links";
import {
  Button,
  ConfirmDialog,
  EmptyState,
  MarginRow,
  Page,
  Panel,
  ProblemMessage,
  Skeleton,
  Table,
} from "../../ui";
import { MockAnalytics } from "../analysis/MockAnalytics";
import { choiceLetter, GRADES, type Grade } from "../practice/practiceLogic";
import {
  choiceNote,
  formatCountdown,
  groupsFor,
  pathLabel,
  questionRows,
  secondsLeft,
  type QuestionRow,
} from "./mockLogic";

type Mock = Schemas["Mock"];
type MockResult = Schemas["MockResult"];
type Attempt = Schemas["AttemptOut"];

function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return now;
}

const resultKey = (id: number) => [...keys.mock(id), "result"] as const;

/** The margin note: one short line that fits the margin column, with the full words for readers. */
function marksNote(value: string | null) {
  return value === null ? (
    <>
      <span aria-hidden="true">{"\u2014"}</span>
      <span className="sr-only">no marks</span>
    </>
  ) : (
    <>
      {formatNumber(value)}
      <span className="sr-only"> marks</span>
    </>
  );
}

function Question({
  mock,
  row,
  answer,
  locked,
  focusOnLoad,
  onExpired,
}: {
  mock: Mock;
  row: QuestionRow;
  answer: Attempt | undefined;
  locked: boolean;
  /** The student picked this question from the list: move to it once it has loaded. */
  focusOnLoad: boolean;
  onExpired: () => void;
}) {
  const top = useRef<HTMLDivElement>(null);
  const { item_id: itemId } = row.question;
  const item = useQuery({
    queryKey: keys.item(itemId),
    // The client types a block's bbox as number[]; the schema's tuple is what ItemView takes.
    queryFn: async () =>
      (await unwrap(
        api.GET("/api/items/{item_id}", { params: { path: { item_id: itemId } } }),
      )) as Schemas["ItemDetail"],
  });
  const [openedAt] = useState(() => Date.now());
  const [revealedByUser, setRevealed] = useState(false);
  const save = useMutation({
    mutationFn: (body: { mcq_choice?: string; grade?: Grade }) =>
      unwrap(
        api.POST("/api/mocks/{mock_id}/answers", {
          params: { path: { mock_id: mock.id } },
          body: {
            item_id: itemId,
            seconds: Math.max(0, Math.round((Date.now() - openedAt) / 1000)),
            ...body,
          },
        }),
      ),
    onSuccess: (saved) => {
      queryClient.setQueryData<Mock>(
        keys.mock(mock.id),
        (current) =>
          current && {
            ...current,
            answers: [...current.answers.filter((a) => a.item_id !== saved.item_id), saved],
          },
      );
      void invalidate(STALE_AFTER.attempt);
    },
    onError: (error) => {
      if (error instanceof ApiProblem && error.code === "mock_expired") onExpired();
    },
  });
  const notes = groupsFor(row.path, mock.choices);
  const loaded = item.isSuccess;
  useEffect(() => {
    if (!focusOnLoad || !loaded) return;
    const heading = top.current?.querySelector("h2");
    if (!heading) return;
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    heading.scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
  }, [focusOnLoad, loaded]);

  if (item.isPending) return <Skeleton label="Loading the question" variant="block" />;
  if (item.isError)
    return <ProblemMessage error={item.error} onRetry={() => void item.refetch()} />;
  const detail = item.data;
  const isMcq = detail.kind === "mcq";
  const chosen = answer?.mcq_choice ?? null;
  const revealed = revealedByUser || answer?.grade != null;
  const expiredError = save.error instanceof ApiProblem && save.error.code === "mock_expired";

  const mcqOptions = (
    <div role="group" aria-label="Choose an answer" className="options">
      {(detail.mcq_options ?? []).map((option, index) => {
        const letter = choiceLetter(index);
        return (
          <Button
            key={letter}
            variant={chosen === letter ? "primary" : "secondary"}
            aria-pressed={chosen === letter}
            disabled={locked || save.isPending}
            onClick={() => save.mutate({ mcq_choice: letter })}
          >
            {`${letter}. ${option}`}
          </Button>
        );
      })}
    </div>
  );

  const actions = (
    <div className="grid gap-3">
      {notes.map((group) => (
        <p key={group.numbers.join(",")} role="note">
          {choiceNote(group)}.
        </p>
      ))}
      {!row.answerable && <p role="note">This question has parts. Answer each part.</p>}
      {row.answerable && !isMcq && revealed && (
        <div role="group" aria-label="How did you do?" className="flex flex-wrap gap-2">
          {GRADES.map((grade) => (
            <Button
              key={grade.value}
              variant={answer?.grade === grade.value ? "primary" : "secondary"}
              aria-pressed={answer?.grade === grade.value}
              disabled={locked || save.isPending}
              onClick={() => save.mutate({ grade: grade.value })}
            >
              {grade.label}
            </Button>
          ))}
        </div>
      )}
      {answer && <p role="status">Answer saved.</p>}
      {expiredError ? (
        <p role="alert">The time limit has passed, so this answer was not saved.</p>
      ) : (
        save.isError && <ProblemMessage error={save.error} />
      )}
    </div>
  );

  // No source page while the mock runs: it may be the Suggested Answers. The result shows it.
  return (
    <div ref={top}>
      <ItemView
        item={detail}
        sourcePage={false}
        answerBeside
        showAnswer={row.answerable && !isMcq && revealed}
        {...(row.answerable && !isMcq && !locked ? { onShowAnswer: () => setRevealed(true) } : {})}
        mcqOptions={row.answerable && isMcq ? mcqOptions : undefined}
        actions={actions}
      />
    </div>
  );
}

function ResultView({ mock }: { mock: Mock }) {
  // Finishing is idempotent on the server, so a finished mock's result is re-derived with it.
  const result = useQuery({
    queryKey: resultKey(mock.id),
    queryFn: () =>
      unwrap(api.POST("/api/mocks/{mock_id}/finish", { params: { path: { mock_id: mock.id } } })),
    staleTime: Infinity,
  });
  const rows = new Map(questionRows(mock.questions).map((r) => [r.question.item_id, r]));
  const score = mock.score === null ? "No score" : formatNumber(mock.score);
  return (
    <Page
      title={`Result: ${mock.document.title}`}
      margin={mock.finished_at ? formatDateTime(mock.finished_at) : undefined}
      context="This mock is finished. Marks for written answers come from your own grades. Open a question to see it beside its source page."
    >
      <Panel title="Score">
        <p>
          <strong>
            {score}
            {mock.max_marks !== null && ` / ${formatNumber(mock.max_marks)}`}
          </strong>{" "}
          marks
        </p>
      </Panel>
      <MockAnalytics mockId={mock.id} />
      {result.isPending ? (
        <Skeleton label="Loading marks per question" variant="rows" />
      ) : result.isError ? (
        <ProblemMessage error={result.error} onRetry={() => void result.refetch()} />
      ) : (
        <Panel title="Marks per question">
          <Table
            caption="Marks per question"
            captionHidden
            columns={[
              { key: "question", header: "Question" },
              { key: "marks", header: "Marks", align: "end" },
              { key: "awarded", header: "Awarded", align: "end" },
              { key: "counted", header: "Counted" },
            ]}
            rows={result.data.results.map((r) => ({
              key: r.item_id,
              cells: {
                question: (
                  <Link to={itemHref(r.item_id)}>
                    {pathLabel(rows.get(r.item_id)?.path ?? r.number)}
                  </Link>
                ),
                marks: r.marks === null ? "" : formatNumber(r.marks),
                awarded: formatNumber(r.awarded),
                counted: r.counted ? "Counted" : "Not counted",
              },
            }))}
            empty="No questions."
          />
        </Panel>
      )}
    </Page>
  );
}

function Active({ mock }: { mock: Mock }) {
  const now = useNow();
  const rows = questionRows(mock.questions);
  const [selectedId, setSelectedId] = useState<number | undefined>(
    () => (rows.find((r) => r.answerable) ?? rows[0])?.question.item_id,
  );
  const [picked, setPicked] = useState(false);
  const [serverExpired, setServerExpired] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const left = secondsLeft(mock.deadline, now);
  const expired = serverExpired || left === 0;
  const answers = new Map(mock.answers.map((a) => [a.item_id, a]));
  const selected = rows.find((r) => r.question.item_id === selectedId);
  const answeredCount = rows.filter((r) => answers.has(r.question.item_id)).length;

  const finish = useMutation({
    mutationFn: () =>
      unwrap(api.POST("/api/mocks/{mock_id}/finish", { params: { path: { mock_id: mock.id } } })),
    onSuccess: (result: MockResult) => {
      queryClient.setQueryData(resultKey(mock.id), result);
      queryClient.setQueryData(keys.mock(mock.id), result.mock);
      setConfirming(false);
      void invalidate(STALE_AFTER.attempt);
    },
  });

  return (
    <Page
      title={mock.document.title}
      margin={
        left === null ? (
          "Untimed"
        ) : (
          <>
            Time left
            <b role="timer" aria-label="Time left" aria-live="off">
              {formatCountdown(left)}
            </b>
          </>
        )
      }
      context={`Started ${formatDateTime(mock.started_at)}. Answers are saved as you give them.`}
      actions={
        <Button variant={expired ? "primary" : "secondary"} onClick={() => setConfirming(true)}>
          Finish mock
        </Button>
      }
    >
      {expired && (
        <div role="alert" className="problem">
          <p className="problem-title">Time is up</p>
          <p>Answers are no longer saved. Finish the mock to see your result.</p>
        </div>
      )}
      <div className="chapter">
        <div className="column">
          <Panel title="Questions" aside={`${answeredCount} answered`}>
            <nav aria-label="Questions" className="margin-grid">
              {rows.map((row) => {
                const answered = answers.has(row.question.item_id);
                return (
                  <MarginRow key={row.question.item_id} note={marksNote(row.question.marks)}>
                    <div className={row.level === 0 ? "" : row.level === 1 ? "pl-6" : "pl-12"}>
                      <Button
                        size="sm"
                        variant={row.question.item_id === selectedId ? "primary" : "secondary"}
                        aria-current={row.question.item_id === selectedId ? "true" : undefined}
                        onClick={() => {
                          setPicked(true);
                          setSelectedId(row.question.item_id);
                        }}
                      >
                        {row.label}
                      </Button>{" "}
                      <span className="text-secondary">
                        {answered ? "answered" : row.answerable ? "not answered" : "has parts"}
                      </span>
                    </div>
                  </MarginRow>
                );
              })}
            </nav>
            {mock.choices.length > 0 && (
              <ul aria-label="Choices in this paper">
                {mock.choices.map((group) => (
                  <li key={group.numbers.join(",")}>{choiceNote(group)}</li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
        <div className="column">
          {selected ? (
            <Question
              key={selected.question.item_id}
              mock={mock}
              row={selected}
              answer={answers.get(selected.question.item_id)}
              locked={expired}
              focusOnLoad={picked}
              onExpired={() => setServerExpired(true)}
            />
          ) : (
            <EmptyState title="This mock has no questions" />
          )}
        </div>
      </div>
      <ConfirmDialog
        open={confirming}
        title="Finish this mock?"
        confirmLabel="Finish mock"
        busy={finish.isPending}
        error={finish.error ?? undefined}
        onConfirm={() => finish.mutate()}
        onCancel={() => setConfirming(false)}
      >
        <p>
          You have answered {answeredCount} of {rows.filter((r) => r.answerable).length} questions.
          A finished mock cannot be changed.
        </p>
      </ConfirmDialog>
    </Page>
  );
}

/** `/mocks/:id`: a running mock, or the result of a finished one. */
export default function MockRun() {
  const id = Number(useParams().id);
  const valid = Number.isInteger(id) && id > 0;
  const mock = useQuery({
    queryKey: keys.mock(id),
    queryFn: () => unwrap(api.GET("/api/mocks/{mock_id}", { params: { path: { mock_id: id } } })),
    enabled: valid,
  });
  if (!valid)
    return (
      <Page title="Mock">
        <EmptyState title="No such mock" action={<Link to="/mocks">Timed papers</Link>} />
      </Page>
    );
  if (mock.isPending)
    return (
      <Page title="Mock">
        <Skeleton label="Loading the mock" variant="block" />
      </Page>
    );
  if (mock.isError)
    return (
      <Page title="Mock" actions={<Link to="/mocks">Timed papers</Link>}>
        <ProblemMessage error={mock.error} onRetry={() => void mock.refetch()} />
      </Page>
    );
  return mock.data.finished_at === null ? (
    <Active mock={mock.data} />
  ) : (
    <ResultView mock={mock.data} />
  );
}
