import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api, invalidate, unwrap, type Schemas } from "../../api/client";
import { keys, STALE_AFTER } from "../../api/keys";
import { ItemView } from "../../features";
import { itemHref, practiceHref, type PracticeMode, type PracticeTarget } from "../../lib/links";
import { ExamLinksPanel, ExaminerCommentsPanel } from "../analysis/ItemPanels";
import { Button, CheckboxField, EmptyState, Page, ProblemMessage, Skeleton } from "../../ui";
import {
  choiceLetter,
  elapsedSeconds,
  GRADES,
  parseMode,
  parseTarget,
  type Grade,
} from "./practiceLogic";

type ItemDetail = Schemas["ItemDetail"];
type Answer = { mcq_choice?: string; grade?: Grade };

function Round({
  item,
  remaining,
  onNext,
}: {
  item: ItemDetail;
  remaining: number;
  onNext: () => void;
}) {
  // The item is fixed for the round: refetches triggered by the attempt never swap it.
  const [startedAt] = useState(() => Date.now());
  const [revealed, setRevealed] = useState(false);
  const [done, setDone] = useState<Schemas["AttemptOut"] | null>(null);
  const attempt = useMutation({
    mutationFn: (answer: Answer) =>
      unwrap(
        api.POST("/api/attempts", {
          body: { item_id: item.id, seconds: elapsedSeconds(startedAt, Date.now()), ...answer },
        }),
      ),
    onSuccess: (saved) => {
      setDone(saved);
      void invalidate(STALE_AFTER.attempt);
    },
  });
  const [showPage, setShowPage] = useState(false);
  const isMcq = item.kind === "mcq";
  const chosen = done?.mcq_choice ?? null;
  const gradeLabel = GRADES.find((g) => g.value === done?.grade)?.label;

  const mcqOptions = (
    <div role="group" aria-label="Choose an answer" className="options">
      {(item.mcq_options ?? []).map((option, index) => {
        const letter = choiceLetter(index);
        const isChosen = chosen === letter;
        const isKey = done !== null && item.mcq_key === letter;
        const marks = [isChosen ? "your answer" : null, isKey ? "correct" : null].filter(Boolean);
        return (
          <Button
            key={letter}
            variant={isChosen ? "primary" : "secondary"}
            aria-pressed={isChosen}
            disabled={done !== null || attempt.isPending}
            data-chosen={isChosen || undefined}
            data-correct={isKey || undefined}
            onClick={() => attempt.mutate({ mcq_choice: letter })}
          >
            {`${letter}. ${option}`}
            {marks.length > 0 && <span className="option-mark">{marks.join(", ")}</span>}
          </Button>
        );
      })}
    </div>
  );

  const actions = (
    <div className="grid gap-3">
      {attempt.isError && <ProblemMessage error={attempt.error} />}
      {isMcq && done && (
        <p role="status">
          {done.correct
            ? "Correct."
            : `Incorrect.${item.mcq_key ? ` The answer is ${item.mcq_key}.` : ""}`}
        </p>
      )}
      {!isMcq && revealed && !done && (
        <div role="group" aria-label="How did you do?" className="flex flex-wrap gap-2">
          {GRADES.map((grade) => (
            <Button
              key={grade.value}
              disabled={attempt.isPending}
              onClick={() => attempt.mutate({ grade: grade.value })}
            >
              {grade.label}
            </Button>
          ))}
        </div>
      )}
      {!isMcq && done && <p role="status">Recorded: {gradeLabel}.</p>}
      {done && (
        <div>
          <Button variant="primary" onClick={onNext}>
            Next question
          </Button>
        </div>
      )}
    </div>
  );

  return (
    <>
      <ItemView
        item={item}
        showAnswer={isMcq ? done !== null : revealed}
        {...(isMcq ? {} : { onShowAnswer: () => setRevealed(true) })}
        mcqOptions={isMcq ? mcqOptions : undefined}
        actions={actions}
        sourcePage={showPage}
        answerBeside
      />
      <div className="session-links">
        <span className="text-secondary" aria-live="polite">
          {remaining} not yet attempted in this set.
        </span>
        <Button
          size="sm"
          variant="quiet"
          aria-expanded={showPage}
          onClick={() => setShowPage(!showPage)}
        >
          {showPage ? "Hide the source page" : "Show the source page"}
        </Button>
        <Link to={itemHref(item.id)}>Read this question in the library</Link>
      </div>
      {/* Held back until the answer is shown: the examiner's comments discuss the answer. */}
      <ExamLinksPanel itemId={item.id} />
      {(isMcq ? done !== null : revealed) && <ExaminerCommentsPanel itemId={item.id} />}
    </>
  );
}

function Session({ target, mode }: { target: PracticeTarget; mode: PracticeMode }) {
  const settings = useQuery({
    queryKey: keys.settings(),
    queryFn: () => unwrap(api.GET("/api/settings")),
  });
  const [outdated, setOutdated] = useState<boolean | undefined>(undefined);
  const [round, setRound] = useState(0);
  // Fetched per round, not through the query cache: the attempt's invalidation must not swap
  // the item under the learner. `loaded` is tagged with its round so a stale item never shows.
  const [loaded, setLoaded] = useState<{ round: number; data: Schemas["NextItem"] } | null>(null);
  const next = useMutation({
    mutationFn: async (forRound: number) => ({
      round: forRound,
      // The client types a block's bbox as number[]; the schema's tuple is what ItemView takes.
      data: (await unwrap(
        api.GET("/api/practice/next", {
          params: { query: { ...target, mode, include_outdated: outdated ?? null } },
        }),
      )) as Schemas["NextItem"],
    }),
    onSuccess: setLoaded,
  });
  const load = next.mutate;
  useEffect(() => {
    load(round);
  }, [load, round]);
  const current = loaded?.round === round ? loaded.data : null;
  const includeOutdated = outdated ?? settings.data?.show_outdated ?? false;

  return (
    <Page title="Practice" titleHidden>
      {next.isError && next.variables === round ? (
        <ProblemMessage error={next.error} onRetry={() => load(round)} />
      ) : current === null ? (
        <Skeleton label="Loading the next question" variant="block" />
      ) : current.item === null ? (
        <EmptyState
          title={
            mode === "unattempted"
              ? "You have attempted everything here"
              : mode === "weak"
                ? "No weak questions here"
                : "No questions here"
          }
          action={
            <div className="flex flex-wrap justify-center gap-x-6">
              {mode !== "any" && (
                <Link to={practiceHref(target, "any")}>Practise any question here</Link>
              )}
              <Link to="/practice">Choose something else</Link>
            </div>
          }
        >
          {mode === "unattempted"
            ? "Every question in this set has an attempt."
            : "Nothing in this set matches."}
        </EmptyState>
      ) : (
        <Round
          key={round}
          item={current.item}
          remaining={current.remaining}
          onNext={() => setRound((r) => r + 1)}
        />
      )}
      <CheckboxField
        label="Include outdated questions"
        name="include_outdated"
        checked={includeOutdated}
        hint="Outdated questions cite law that has since changed."
        onChange={(checked) => {
          setOutdated(checked);
          setRound((r) => r + 1);
        }}
      />
    </Page>
  );
}

/** `/practice/session?concept=|document=&mode=`: one question at a time. */
export default function PracticeSession() {
  const [params] = useSearchParams();
  const target = parseTarget(params);
  if (!target) {
    return (
      <Page title="Practice">
        <EmptyState
          title="Nothing chosen"
          action={<Link to="/practice">Choose what to practise</Link>}
        >
          A session needs a concept or a document.
        </EmptyState>
      </Page>
    );
  }
  return <Session key={params.toString()} target={target} mode={parseMode(params.get("mode"))} />;
}
