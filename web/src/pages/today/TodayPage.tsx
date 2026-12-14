import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, invalidate, meQuery, unwrap, type Schemas } from "../../api/client";
import { keys, STALE_AFTER } from "../../api/keys";
import { displayTitle, formatDay, formatNumber } from "../../lib/format";
import { conceptHref, dayHref, practiceHref, sheetHref } from "../../lib/links";
import {
  Badge,
  Button,
  EmptyState,
  MarginRow,
  Page,
  Panel,
  PASS_LABELS,
  ProblemMessage,
  Skeleton,
  Table,
  TextLink,
  useToast,
  type PassNo,
} from "../../ui";
import { RiskCard } from "../analysis/RiskViews";
import { addDays } from "../plan/dates";
import { PlannedList } from "./PlannedList";
import {
  Loaded,
  MarkLine,
  RowShell,
  SETTINGS_PATH,
  useCalendar,
  useStudySettings,
  VIA_NOTE,
} from "../plan/shared";

function scheduledLater(n: number): string {
  return `${n} more ${n === 1 ? "is" : "are"} scheduled for later.`;
}

type MarkTarget = { concept: number; title: string; pass: PassNo };

/** How far ahead the planned list looks, to tell "no plan" from "nothing today". */
const LOOKAHEAD_DAYS = 13;

function useMarkToday(today: string) {
  const toast = useToast();
  const [problem, setProblem] = useState<unknown>(null);
  const mutation = useMutation({
    mutationFn: (target: MarkTarget) =>
      unwrap(
        api.POST("/api/study/marks", {
          body: { concept_id: target.concept, pass_no: target.pass, day: today, apply: true },
        }),
      ),
    onSuccess: (result, target) => {
      setProblem(null);
      const topics = 1 + result.cascaded.length;
      toast.show({
        message: result.already_done
          ? `${target.title} was already marked`
          : `Marked ${target.title} as studied (${topics} ${topics === 1 ? "topic" : "topics"})`,
      });
      void invalidate(STALE_AFTER.study);
    },
    onError: setProblem,
  });
  return { mutation, problem };
}

function MarkButton({
  target,
  mutation,
}: {
  target: MarkTarget;
  mutation: ReturnType<typeof useMarkToday>["mutation"];
}) {
  const busy =
    mutation.isPending &&
    mutation.variables.concept === target.concept &&
    mutation.variables.pass === target.pass;
  return (
    <Button
      size="sm"
      busy={busy}
      aria-label={`Mark as studied: ${target.title}, ${PASS_LABELS[target.pass]}`}
      onClick={() => mutation.mutate(target)}
    >
      Mark as studied
    </Button>
  );
}

function PlannedToday({
  today,
  mutation,
}: {
  today: string;
  mutation: ReturnType<typeof useMarkToday>["mutation"];
}) {
  const calendar = useCalendar(today, addDays(today, LOOKAHEAD_DAYS));
  const settings = useStudySettings();
  return (
    <Panel title="Planned today">
      <Loaded query={calendar} label="Loading today's plan">
        {({ days }) => {
          const planned = days[0]?.planned ?? [];
          if (planned.length > 0) {
            return (
              <PlannedList
                entries={planned}
                actions={(entry) => (
                  <>
                    <TextLink quiet to={practiceHref({ concept: entry.concept.id })}>
                      Practise
                    </TextLink>
                    {!entry.done && (
                      <MarkButton
                        mutation={mutation}
                        target={{
                          concept: entry.concept.id,
                          title: entry.concept.title,
                          pass: entry.pass_no,
                        }}
                      />
                    )}
                  </>
                )}
              />
            );
          }
          const next = days.find((day) => day.planned.length > 0);
          const noExam = settings.data !== undefined && settings.data.exam_date === null;
          return (
            <MarginRow>
              {next ? (
                <EmptyState title="Nothing planned today.">
                  The next planned day is{" "}
                  <TextLink to={dayHref(next.day)}>{formatDay(next.day)}</TextLink>.
                </EmptyState>
              ) : noExam ? (
                <EmptyState title="No plan yet.">
                  A plan needs an exam date.{" "}
                  <TextLink to={SETTINGS_PATH}>Set it in Settings</TextLink>, then draft a plan.
                </EmptyState>
              ) : (
                <EmptyState title="No plan yet. Draft one.">
                  Planned topics and revisions for the coming days fill this list.{" "}
                  <TextLink to="/plan/draft">Draft a plan</TextLink>.
                </EmptyState>
              )}
            </MarginRow>
          );
        }}
      </Loaded>
    </Panel>
  );
}

function RevisionsDue({
  today,
  mutation,
}: {
  today: string;
  mutation: ReturnType<typeof useMarkToday>["mutation"];
}) {
  const queue = useQuery({
    queryKey: keys.revisionQueue(),
    queryFn: () => unwrap(api.GET("/api/revision-queue")),
  });
  return (
    <Panel title="Revisions due">
      <Loaded query={queue} label="Loading revisions">
        {({ entries }) => {
          const due = entries.filter((entry) => entry.due <= today);
          const later = entries.length - due.length;
          if (due.length === 0) {
            return (
              <MarginRow>
                <EmptyState title="No revisions due.">
                  A topic joins this list once its revision interval has passed after you mark the
                  earlier pass.
                  {later > 0 && ` ${scheduledLater(later)}`}
                </EmptyState>
              </MarginRow>
            );
          }
          return (
            <>
              {due.map((entry) => (
                <MarginRow
                  key={`${entry.concept.id}-${entry.pass_no}`}
                  note={
                    entry.overdue_days > 0 ? (
                      <span className="text-margin">
                        <b>{entry.overdue_days}</b>
                        {entry.overdue_days === 1 ? "day late" : "days late"}
                      </span>
                    ) : (
                      "due today"
                    )
                  }
                >
                  <RowShell
                    actions={
                      <>
                        {entry.sheet_id != null && (
                          <TextLink to={sheetHref(entry.sheet_id)}>Revision sheet</TextLink>
                        )}
                        <TextLink to={practiceHref({ concept: entry.concept.id })}>
                          Practise
                        </TextLink>
                        <MarkButton
                          mutation={mutation}
                          target={{
                            concept: entry.concept.id,
                            title: entry.concept.title,
                            pass: entry.pass_no,
                          }}
                        />
                      </>
                    }
                  >
                    <span>
                      <Badge kind="pass" pass={entry.pass_no} />{" "}
                      <TextLink to={conceptHref(entry.concept.id)}>
                        {displayTitle(entry.concept.title)}
                      </TextLink>{" "}
                      <span className="text-secondary">
                        {entry.concept.path}, due {formatDay(entry.due)}
                        {entry.compressed ? " (shortened before the exam)" : ""}
                      </span>
                    </span>
                  </RowShell>
                </MarginRow>
              ))}
              {later > 0 && (
                <MarginRow>
                  <p className="text-secondary">{scheduledLater(later)}</p>
                </MarginRow>
              )}
            </>
          );
        }}
      </Loaded>
    </Panel>
  );
}

function LearntToday({ today }: { today: string }) {
  const calendar = useCalendar(today, addDays(today, LOOKAHEAD_DAYS));
  return (
    <Panel title="Learnt today">
      <Loaded query={calendar} label="Loading what you learnt today">
        {({ days }) => {
          const learnt = days[0]?.learnt ?? [];
          if (learnt.length === 0) {
            return (
              <MarginRow>
                <EmptyState title="Nothing logged today.">
                  Topics you mark as studied today appear here.
                </EmptyState>
              </MarginRow>
            );
          }
          return learnt.map((mark) => (
            <MarginRow key={`${mark.concept.id}-${mark.pass_no}`} note={VIA_NOTE[mark.via]}>
              <RowShell>
                <MarkLine mark={mark} />
              </RowShell>
            </MarginRow>
          ));
        }}
      </Loaded>
    </Panel>
  );
}

type Progress = Schemas["Progress"];

const PASS_COLUMNS = [1, 2, 3, 4] as const;

function ProgressLines({ progress, papers }: { progress: Progress; papers: number[] }) {
  const shown = progress.papers.filter((p) => papers.includes(p.paper));
  if (shown.length === 0) {
    return (
      <MarginRow>
        <EmptyState title="No papers selected.">
          Choose your papers in <TextLink to={SETTINGS_PATH}>Settings</TextLink>.
        </EmptyState>
      </MarginRow>
    );
  }
  return (
    <MarginRow>
      <Table
        caption="Topics studied in each pass, and pages read, by paper"
        columns={[
          { key: "paper", header: "Paper" },
          ...PASS_COLUMNS.map((pass) => ({
            key: `pass${pass}` as const,
            header: PASS_LABELS[pass],
            align: "end" as const,
          })),
          { key: "pages", header: "Pages read", align: "end" as const },
        ]}
        rows={shown.map((paper) => ({
          key: paper.paper,
          cells: {
            paper: `Paper ${paper.paper}`,
            ...Object.fromEntries(
              PASS_COLUMNS.map((no) => {
                const pass = paper.passes.find((p) => p.pass_no === no);
                return [
                  `pass${no}`,
                  pass ? `${formatNumber(pass.done)} of ${formatNumber(pass.total)} topics` : "",
                ];
              }),
            ),
            pages:
              paper.pages_total === 0
                ? "cited by section, no page count"
                : `${formatNumber(paper.pages_done)} of ${formatNumber(paper.pages_total)} pages`,
          } as Record<"paper" | "pass1" | "pass2" | "pass3" | "pass4" | "pages", string>,
        }))}
      />
    </MarginRow>
  );
}

function ProgressPanel() {
  const progress = useQuery({
    queryKey: keys.progress(),
    queryFn: () => unwrap(api.GET("/api/progress")),
  });
  const settings = useStudySettings();
  return (
    <Panel title="Progress">
      {progress.isPending || settings.isPending ? (
        <Skeleton label="Loading progress" variant="rows" lines={2} />
      ) : progress.isError || settings.isError ? (
        <ProblemMessage
          error={progress.error ?? settings.error}
          onRetry={() => {
            void progress.refetch();
            void settings.refetch();
          }}
        />
      ) : (
        <ProgressLines progress={progress.data} papers={settings.data.papers} />
      )}
    </Panel>
  );
}

export default function TodayPage() {
  const me = useQuery(meQuery);
  const settings = useStudySettings();
  const today = me.data?.today;
  const { mutation, problem } = useMarkToday(today ?? "");
  const examDate = settings.data?.exam_date;
  const toExam =
    today && examDate ? Math.round((Date.parse(examDate) - Date.parse(today)) / 86_400_000) : null;
  return (
    <Page
      title="Today"
      margin={today ? formatDay(today) : undefined}
      context={
        toExam !== null
          ? `${formatNumber(toExam)} days to the exam on ${formatDay(examDate!)}`
          : undefined
      }
    >
      {me.isError && <ProblemMessage error={me.error} />}
      {problem !== null && <ProblemMessage error={problem} />}
      {today ? (
        <>
          <PlannedToday today={today} mutation={mutation} />
          <RevisionsDue today={today} mutation={mutation} />
          <RiskCard />
          <LearntToday today={today} />
          <ProgressPanel />
        </>
      ) : (
        !me.isError && <Skeleton label="Loading today" variant="rows" />
      )}
    </Page>
  );
}
