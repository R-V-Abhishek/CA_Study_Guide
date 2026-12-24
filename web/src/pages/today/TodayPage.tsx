import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api, invalidate, meQuery, unwrap, type Schemas } from "../../api/client";
import { keys, STALE_AFTER } from "../../api/keys";
import { displayTitle, formatDay, formatNumber, formatWeekday } from "../../lib/format";
import { chapterHref } from "../../lib/links";
import {
  Button,
  Columns,
  ConfirmDialog,
  EmptyState,
  Page,
  Panel,
  ProblemMessage,
  Skeleton,
  TextLink,
  useToast,
} from "../../ui";
import { addDays, daysBetween, isIsoDay } from "../plan/dates";
import { Loaded, pagesText, SETTINGS_PATH, useCalendar, useStudySettings } from "../plan/shared";
import { ChapterList } from "./ChapterList";
import { chapterRows, taskLine, totalPages, verb, type ChapterRow } from "./chapterRows";
import { useEntryMarks, type EntryMarks } from "./useEntryMarks";

type CalendarDay = Schemas["CalendarDay"];
type RevisionDue = Schemas["RevisionDue"];

/** How far ahead the page looks, to tell "no plan" from "nothing today". */
const LOOKAHEAD_DAYS = 13;
const STRIP_DAYS = 7;
const DUE_SHOWN = 3;

function WeekStrip({ days, today, chosen }: { days: string[]; today: string; chosen: string }) {
  return (
    <nav aria-label="Next seven days">
      <ul className="week-strip">
        {days.map((day) => (
          <li key={day}>
            <Link
              to={day === today ? "/" : `/?day=${day}`}
              aria-current={day === chosen ? "date" : undefined}
            >
              <span>{formatWeekday(day)}</span> <b>{Number(day.slice(8))}</b>
              <span className="sr-only"> {formatDay(day, { year: false }).split(" ")[1]}</span>
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}

function NextUp({ row, marks }: { row: ChapterRow; marks: EntryMarks }) {
  return (
    <section className="next-up" aria-label="Next chapter">
      <h2>{row.title}</h2>
      <p>{taskLine(row)}</p>
      <div className="next-up-actions">
        <Link
          className="btn btn-primary btn-md"
          to={chapterHref(row.concept.id, { topic: row.entries[0]!.concept.id })}
        >
          {row.pass === 1 ? "Start reading" : "Start revising"}
        </Link>
        <Button
          variant="quiet"
          busy={marks.busyKey === row.key}
          aria-label={`${verb(row)} ${row.title}: mark as done`}
          onClick={() => marks.set(row, true)}
        >
          Mark as done
        </Button>
      </div>
    </section>
  );
}

function NoPlan({ days }: { days: readonly CalendarDay[] }) {
  const settings = useStudySettings();
  const next = days.find((day) => day.planned.length > 0);
  if (next)
    return (
      <EmptyState title="Nothing planned today.">
        The next planned day is <TextLink to={`/?day=${next.day}`}>{formatDay(next.day)}</TextLink>.
      </EmptyState>
    );
  if (settings.data?.exam_date === null)
    return (
      <EmptyState title="No plan yet.">
        A plan needs an exam date. <TextLink to={SETTINGS_PATH}>Set it in Settings</TextLink>, then
        draft a plan.
      </EmptyState>
    );
  return (
    <EmptyState title="No plan yet.">
      <TextLink to="/plan/draft">Draft a plan</TextLink> to fill your days up to the exam.
    </EmptyState>
  );
}

function useMarkDue(today: string) {
  const toast = useToast();
  return useMutation({
    mutationFn: (due: RevisionDue) =>
      unwrap(
        api.POST("/api/study/marks", {
          body: { concept_id: due.concept.id, pass_no: due.pass_no, day: today, apply: true },
        }),
      ),
    onSuccess: (_result, due) => {
      toast.show({ message: `Marked ${displayTitle(due.concept.title)}` });
      return invalidate(STALE_AFTER.study);
    },
  });
}

/** Revisions whose interval has passed. Hidden when there are none. */
function RevisionsDue({ today }: { today: string }) {
  const [all, setAll] = useState(false);
  const mark = useMarkDue(today);
  const queue = useQuery({
    queryKey: keys.revisionQueue(),
    queryFn: () => unwrap(api.GET("/api/revision-queue")),
  });
  if (queue.isError)
    return <ProblemMessage error={queue.error} onRetry={() => void queue.refetch()} />;
  const due = (queue.data?.entries ?? []).filter((entry) => entry.due <= today);
  if (due.length === 0) return null;
  return (
    <Panel
      title="Revisions due"
      aside={
        due.length > DUE_SHOWN && (
          <Button size="sm" variant="quiet" onClick={() => setAll(!all)}>
            {all ? "Show fewer" : `Show all ${formatNumber(due.length)}`}
          </Button>
        )
      }
    >
      {mark.isError && <ProblemMessage error={mark.error} />}
      <ul className="chapter-list" aria-label="Revisions due">
        {(all ? due : due.slice(0, DUE_SHOWN)).map((entry) => (
          <li key={`${entry.concept.id}-${entry.pass_no}`}>
            <input
              type="checkbox"
              aria-label={`Revise ${displayTitle(entry.concept.title)}: done`}
              checked={mark.isPending && mark.variables === entry}
              disabled={mark.isPending}
              onChange={() => mark.mutate(entry)}
            />
            <Link className="row-link chapter-list-title" to={chapterHref(entry.concept.id)}>
              {displayTitle(entry.concept.title)}
            </Link>
            <span className="chapter-list-paper">Paper {entry.concept.paper}</span>
            <span className="chapter-list-pages">
              {entry.overdue_days > 0
                ? `${entry.overdue_days} ${entry.overdue_days === 1 ? "day" : "days"} late`
                : "today"}
            </span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function DayPlan({ day, rows, marks }: { day: string; rows: ChapterRow[]; marks?: EntryMarks }) {
  const label = marks ? "Later today" : `${formatWeekday(day)} ${formatDay(day, { year: false })}`;
  const chapters = `${rows.length} ${rows.length === 1 ? "chapter" : "chapters"}`;
  return (
    <Panel title={label} aside={rows.length > 0 && `${chapters}, ${pagesText(totalPages(rows))}`}>
      {rows.length > 0 ? (
        <ChapterList rows={rows} label={label} {...(marks ? { marks } : {})} />
      ) : (
        <EmptyState title={marks ? "Nothing else today." : "Nothing planned on this day."} />
      )}
    </Panel>
  );
}

function TodayLoaded({ today, days }: { today: string; days: CalendarDay[] }) {
  const [params] = useSearchParams();
  const marks = useEntryMarks();
  const settings = useStudySettings();
  const strip = Array.from({ length: STRIP_DAYS }, (_, i) => addDays(today, i));
  const asked = params.get("day");
  const chosen = isIsoDay(asked) && days.some((day) => day.day === asked) ? asked : today;
  const rows = chapterRows(days[0]?.planned ?? []);
  const next = rows.find((row) => !row.done);
  const exam = settings.data?.exam_date;
  const toExam = exam ? daysBetween(today, exam) : null;
  return (
    <>
      <Columns
        start={
          <>
            <WeekStrip days={strip} today={today} chosen={chosen} />
            {marks.problem !== null && <ProblemMessage error={marks.problem} />}
            {next ? (
              <NextUp row={next} marks={marks} />
            ) : rows.length > 0 ? (
              <section className="next-up" aria-label="Next chapter">
                <h2>Done for today</h2>
                <p>{pagesText(totalPages(rows))} covered.</p>
                <div className="next-up-actions">
                  <Link className="btn btn-primary btn-md" to="/practice">
                    Practise questions
                  </Link>
                </div>
              </section>
            ) : (
              <section className="next-up" aria-label="Next chapter">
                <NoPlan days={days} />
              </section>
            )}
            {toExam !== null && toExam >= 0 && (
              <p className="today-countdown">
                {formatNumber(toExam)} {toExam === 1 ? "day" : "days"} to go
              </p>
            )}
          </>
        }
        end={
          <>
            {chosen === today ? (
              rows.length > 0 && (
                <DayPlan day={today} rows={rows.filter((row) => row !== next)} marks={marks} />
              )
            ) : (
              <DayPlan
                day={chosen}
                rows={chapterRows(days.find((day) => day.day === chosen)?.planned ?? [])}
              />
            )}
            <RevisionsDue today={today} />
          </>
        }
      />
      <ConfirmDialog
        open={marks.ask !== null}
        title="Mark the first read as done too?"
        confirmLabel="Mark both as done"
        busy={marks.busyKey !== null}
        onConfirm={marks.confirm}
        onCancel={marks.cancel}
      >
        <p>
          The earlier pass of {marks.ask?.title} isn&apos;t marked yet, and a revision comes after
          it. Both will be logged today, for the planned topics only.
        </p>
      </ConfirmDialog>
    </>
  );
}

/** `/`: the next chapter, the rest of the day, and the week ahead. */
export default function TodayPage() {
  const me = useQuery(meQuery);
  const today = me.data?.today;
  return (
    <Page title="Today" titleHidden>
      {me.isError && <ProblemMessage error={me.error} />}
      {today ? <TodayDays today={today} /> : !me.isError && <Skeleton label="Loading today" />}
    </Page>
  );
}

function TodayDays({ today }: { today: string }) {
  const calendar = useCalendar(today, addDays(today, LOOKAHEAD_DAYS));
  return (
    <Loaded query={calendar} label="Loading today's plan">
      {({ days }) => <TodayLoaded today={today} days={days} />}
    </Loaded>
  );
}
