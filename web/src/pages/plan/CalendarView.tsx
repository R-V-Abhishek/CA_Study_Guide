import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type DragEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { api, invalidate, meQuery, unwrap, type Schemas } from "../../api/client";
import { STALE_AFTER } from "../../api/keys";
import { formatDay, formatNumber, formatWeekday } from "../../lib/format";
import { dayHref } from "../../lib/links";
import {
  Button,
  Columns,
  EmptyState,
  MarginRow,
  Panel,
  ProblemMessage,
  Skeleton,
  TextField,
  TextLink,
  useToast,
} from "../../ui";
import {
  isIsoDay,
  isMonth,
  monthLabel,
  monthOf,
  monthRange,
  monthWeeks,
  shiftMonth,
  weekStart,
} from "./dates";
import { ChapterList } from "../today/ChapterList";
import { chapterRows } from "../today/chapterRows";
import { PlanFrame } from "./PlanFrame";
import { buildSegments, foldLabel, visibleWeeks } from "./weeks";
import { EntryLine, pagesText, useCalendar, type PlanEntry } from "./shared";

type CalendarDay = Schemas["CalendarDay"];
type View = "month" | "weeks";

function topicCount(n: number): string {
  return `${formatNumber(n)} ${n === 1 ? "topic" : "topics"}`;
}

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function useMoveEntry(onMoved?: (day: string) => void) {
  const toast = useToast();
  const [problem, setProblem] = useState<unknown>(null);
  const mutation = useMutation({
    mutationFn: ({ entry, day }: { entry: PlanEntry; day: string }) =>
      unwrap(
        api.PATCH("/api/plan/entries/{entry_id}", {
          params: { path: { entry_id: entry.id! } },
          body: { day },
        }),
      ),
    onSuccess: (moved) => {
      setProblem(null);
      toast.show({ message: `Moved ${moved.concept.title} to ${formatDay(moved.day)}` });
      onMoved?.(moved.day);
      void invalidate(STALE_AFTER.study);
    },
    onError: setProblem,
  });
  return { move: mutation.mutate, problem, pending: mutation.isPending };
}

function MonthGrid({
  month,
  days,
  today,
  chosen,
}: {
  month: string;
  days: CalendarDay[];
  today: string;
  chosen: string;
}) {
  const byDay = new Map(days.map((day) => [day.day, day]));
  return (
    <table className="w-full table-fixed border-collapse text-sm">
      <caption className="sr-only">
        Pages planned and pages learnt each day in {monthLabel(month)}
      </caption>
      <thead>
        <tr>
          {WEEKDAYS.map((name) => (
            <th key={name} scope="col" className="py-1 text-left font-normal text-secondary">
              {name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {monthWeeks(month).map((week) => (
          <tr key={week[0]}>
            {week.map((day) => {
              const entry = byDay.get(day);
              const planned = entry?.planned_pages ?? 0;
              const learnt = entry?.learnt_pages ?? 0;
              // Learnt pages only mean something once the day has come.
              const counted = day <= today;
              return (
                <td key={day} className="border border-rule p-0 align-top">
                  <Link
                    to={`?${new URLSearchParams({ month, day })}`}
                    replace
                    aria-current={day === today ? "date" : undefined}
                    data-chosen={day === chosen || undefined}
                    data-outside={monthOf(day) !== month}
                    className="cal-cell"
                  >
                    <span className={day === today ? "font-semibold" : ""}>
                      {Number(day.slice(8))}
                    </span>{" "}
                    <span className="sr-only">
                      {formatDay(day).split(" ").slice(1).join(" ")}: {pagesText(planned)} planned
                      {counted ? `, ${pagesText(learnt)} learnt` : ""}
                      {day === today ? ", today" : ""}.
                    </span>
                    <span className="cal-figure" aria-hidden="true">
                      {counted ? (
                        planned > 0 || learnt > 0 ? (
                          <>
                            <span>{formatNumber(planned)}</span>
                            <span>/{formatNumber(learnt)}</span>
                          </>
                        ) : null
                      ) : planned > 0 ? (
                        <span>{formatNumber(planned)}</span>
                      ) : null}
                    </span>
                  </Link>
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** The chosen day beside the month: its chapters, and what was learnt. */
function DayPanel({ day, today, info }: { day: string; today: string; info?: CalendarDay }) {
  const rows = chapterRows(info?.planned ?? []);
  const label = `${formatWeekday(day)} ${formatDay(day, { year: false })}`;
  const learnt = info?.learnt.length ?? 0;
  return (
    <Panel
      title={day === today ? `Today, ${label}` : label}
      aside={rows.length > 0 && pagesText(info?.planned_pages ?? 0)}
    >
      {rows.length > 0 ? (
        <ChapterList rows={rows} label={`Planned on ${label}`} />
      ) : (
        <EmptyState title="Nothing planned on this day." />
      )}
      <p className="day-more">
        {day <= today && (
          <span className="text-secondary">
            {learnt === 0
              ? "Nothing marked as learnt."
              : `${topicCount(learnt)} learnt, ${pagesText(info?.learnt_pages ?? 0)}.`}{" "}
          </span>
        )}
        <TextLink to={dayHref(day)}>Topic by topic</TextLink>
      </p>
    </Panel>
  );
}

function MoveControl({
  entry,
  today,
  onMove,
  pending,
}: {
  entry: PlanEntry;
  today: string;
  onMove: (entry: PlanEntry, day: string) => void;
  pending: boolean;
}) {
  const [target, setTarget] = useState("");
  return (
    <form
      className="mt-1 flex flex-wrap items-end gap-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (target) onMove(entry, target);
      }}
    >
      <TextField
        label="Move to…"
        name="day"
        type="date"
        min={today}
        value={target}
        onChange={setTarget}
      />
      <Button type="submit" size="sm" busy={pending} disabled={!target || target === entry.day}>
        Move
      </Button>
    </form>
  );
}

function WeekList({
  month,
  days,
  today,
  edit,
}: {
  month: string;
  days: CalendarDay[];
  today: string;
  edit: boolean;
}) {
  const byDay = new Map(days.map((day) => [day.day, day]));
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const [showEarlier, setShowEarlier] = useState(false);
  const setDayOpen = (day: string, value: boolean) =>
    setOpen((current) => {
      const next = new Set(current);
      if (value) next.add(day);
      else next.delete(day);
      return next;
    });
  const { move, problem, pending } = useMoveEntry((day) => setDayOpen(day, true));
  const [over, setOver] = useState<string | null>(null);
  const droppable = (day: string) => edit && day >= today;
  const onDrop = (event: DragEvent, day: string) => {
    event.preventDefault();
    setOver(null);
    const id = Number(event.dataTransfer.getData("text/plain"));
    const entry = days.flatMap((d) => d.planned).find((e) => e.id === id);
    if (entry && entry.day !== day) move({ entry, day });
  };
  const { weeks, hidden } = visibleWeeks(month, today, showEarlier);
  const segments = buildSegments(weeks, today, (day) => {
    const info = byDay.get(day);
    return (
      !info || (info.planned_pages === 0 && info.learnt_pages === 0 && info.planned.length === 0)
    );
  });
  // The first row of each week carries the week's margin note.
  const weekNoted = new Set<string>();
  const firstOfWeek = segments.map((segment) => {
    const week = weekStart(segment.kind === "day" ? segment.day : segment.from);
    if (weekNoted.has(week)) return false;
    weekNoted.add(week);
    return true;
  });
  return (
    <>
      {problem !== null && (
        <MarginRow>
          <ProblemMessage error={problem} />
        </MarginRow>
      )}
      {hidden > 0 && (
        <MarginRow>
          <div className="py-1">
            <Button size="sm" variant="quiet" onClick={() => setShowEarlier(true)}>
              Show earlier weeks
            </Button>
          </div>
        </MarginRow>
      )}
      {segments.map((segment, index) => {
        const first = segment.kind === "day" ? segment.day : segment.from;
        const week = weekStart(first);
        const note = firstOfWeek[index] ? (
          <b>Week of {formatDay(week, { year: false })}</b>
        ) : undefined;
        if (segment.kind === "fold") {
          return (
            <MarginRow key={`fold-${segment.from}`} note={note}>
              <p className="day-fold m-0 border-b border-rule py-2">
                {foldLabel(segment.from, segment.to)}: nothing planned
              </p>
            </MarginRow>
          );
        }
        const day = segment.day;
        const info = byDay.get(day);
        const planned = info?.planned ?? [];
        const isOpen = open.has(day);
        const counted = day <= today;
        const label = `${formatWeekday(day)} ${formatDay(day, { year: false })}`;
        const stats =
          !info || (info.planned_pages === 0 && info.learnt_pages === 0)
            ? "nothing planned"
            : [
                `${pagesText(info.planned_pages)} planned`,
                counted ? `${pagesText(info.learnt_pages)} learnt` : null,
                planned.length > 0 ? topicCount(planned.length) : null,
              ]
                .filter(Boolean)
                .join(", ");
        return (
          <MarginRow key={day} note={note}>
            <div
              data-day={day}
              onDragOver={(event) => {
                if (droppable(day)) {
                  event.preventDefault();
                  setOver(day);
                }
              }}
              onDragLeave={() => setOver((current) => (current === day ? null : current))}
              onDrop={(event) => droppable(day) && onDrop(event, day)}
              className={`border-b border-rule py-2 ${over === day ? "bg-ledger-surface" : ""}`}
            >
              <div className="day-line">
                <h3>
                  <TextLink quiet to={dayHref(day)}>
                    {label}
                  </TextLink>
                  {day === today && <span className="font-normal text-secondary"> today</span>}
                </h3>
                <span className="day-stats">{stats}</span>
                {planned.length > 0 && (
                  <Button
                    size="sm"
                    variant="quiet"
                    aria-expanded={isOpen}
                    aria-label={`${isOpen ? "Hide" : "Show"} entries, ${label}`}
                    onClick={() => setDayOpen(day, !isOpen)}
                  >
                    {isOpen ? "Hide entries" : "Show entries"}
                  </Button>
                )}
              </div>
              {isOpen && planned.length > 0 && (
                <ul className="m-0 list-none p-0">
                  {planned.map((entry) => (
                    <li
                      key={entry.id ?? `${entry.concept.id}-${entry.pass_no}`}
                      draggable={edit && entry.id !== null}
                      onDragStart={(event) => {
                        event.dataTransfer.setData("text/plain", String(entry.id));
                        event.dataTransfer.effectAllowed = "move";
                      }}
                      className={`py-1 ${edit && entry.id !== null ? "cursor-grab" : ""}`}
                    >
                      <EntryLine entry={entry} />
                      {edit && entry.id !== null && (
                        <MoveControl
                          entry={entry}
                          today={today}
                          pending={pending}
                          onMove={(e, d) => move({ entry: e, day: d })}
                        />
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </MarginRow>
        );
      })}
    </>
  );
}

export default function CalendarView() {
  const me = useQuery(meQuery);
  const [params, setParams] = useSearchParams();
  const today = me.data?.today;
  const requested = params.get("month");
  const month = isMonth(requested) ? requested : today ? monthOf(today) : null;
  const view: View = params.get("view") === "weeks" ? "weeks" : "month";
  const askedDay = params.get("day");
  const [edit, setEdit] = useState(false);
  const range = month ? monthRange(month) : { from: "", to: "" };
  const calendar = useCalendar(range.from, range.to);
  const link = (target: string, label: string) => (
    <TextLink
      quiet
      to={`?${new URLSearchParams({ month: target, ...(view === "weeks" ? { view } : {}) })}`}
    >
      {label}
    </TextLink>
  );
  const setView = (next: View) => {
    const copy = new URLSearchParams(params);
    if (next === "weeks") copy.set("view", "weeks");
    else {
      copy.delete("view");
      setEdit(false);
    }
    setParams(copy);
  };
  if (!today || !month) {
    return (
      <PlanFrame>
        {me.isError ? <ProblemMessage error={me.error} /> : <Skeleton label="Loading calendar" />}
      </PlanFrame>
    );
  }
  const totals = calendar.data?.days.reduce(
    (sum, day) => ({
      planned: sum.planned + day.planned_pages,
      learnt: sum.learnt + day.learnt_pages,
    }),
    { planned: 0, learnt: 0 },
  );
  const chosen =
    isIsoDay(askedDay) && askedDay >= range.from && askedDay <= range.to
      ? askedDay
      : monthOf(today) === month
        ? today
        : `${month}-01`;
  const main = (
    <Panel
      title={monthLabel(month)}
      aside={
        <span className="flex flex-wrap items-baseline gap-3">
          {link(shiftMonth(month, -1), "Previous month")}
          {link(monthOf(today), "This month")}
          {link(shiftMonth(month, 1), "Next month")}
        </span>
      }
    >
      <MarginRow>
        <div className="flex flex-wrap items-baseline justify-between gap-2 py-2">
          <span className="flex gap-2">
            <Button
              size="sm"
              variant={view === "month" ? "primary" : "secondary"}
              aria-pressed={view === "month"}
              onClick={() => setView("month")}
            >
              Month
            </Button>
            <Button
              size="sm"
              variant={view === "weeks" ? "primary" : "secondary"}
              aria-pressed={view === "weeks"}
              onClick={() => setView("weeks")}
            >
              Weeks
            </Button>
            {view === "weeks" && (
              <Button
                size="sm"
                variant={edit ? "primary" : "secondary"}
                aria-pressed={edit}
                onClick={() => setEdit(!edit)}
              >
                Edit plan
              </Button>
            )}
          </span>
          {totals && (
            <span className="text-secondary">
              {formatNumber(totals.planned)} pages planned, {formatNumber(totals.learnt)} learnt
            </span>
          )}
        </div>
        {edit && (
          <p className="text-secondary">
            Drag a planned entry to another day, or use its “Move to…” field. A moved entry becomes
            manual: a new draft keeps it where you put it.
          </p>
        )}
      </MarginRow>
      {calendar.isPending ? (
        <MarginRow>
          <Skeleton label="Loading the calendar" variant="rows" />
        </MarginRow>
      ) : calendar.isError ? (
        <MarginRow>
          <ProblemMessage error={calendar.error} onRetry={() => void calendar.refetch()} />
        </MarginRow>
      ) : view === "month" ? (
        <MarginRow>
          <MonthGrid month={month} days={calendar.data.days} today={today} chosen={chosen} />
        </MarginRow>
      ) : (
        <WeekList month={month} days={calendar.data.days} today={today} edit={edit} />
      )}
    </Panel>
  );
  const info = calendar.data?.days.find((day) => day.day === chosen);
  return (
    <PlanFrame>
      {view === "weeks" ? (
        main
      ) : (
        <Columns
          start={main}
          end={calendar.data && <DayPanel day={chosen} today={today} {...(info ? { info } : {})} />}
        />
      )}
    </PlanFrame>
  );
}
