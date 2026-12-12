import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router";
import { meQuery } from "../../api/client";
import { formatDay, formatWeekday } from "../../lib/format";
import { dayHref } from "../../lib/links";
import { EmptyState, MarginRow, Panel, TextLink } from "../../ui";
import { addDays, isIsoDay } from "./dates";
import { PlanFrame } from "./PlanFrame";
import { EntryLine, Loaded, MarkLine, RowShell, useCalendar, VIA_NOTE } from "./shared";

function DayLedger({ day, today }: { day: string; today: string }) {
  const calendar = useCalendar(day, day);
  return (
    <Panel
      title={`${formatWeekday(day)} ${formatDay(day)}`}
      margin={day === today ? "today" : day < today ? "past" : "ahead"}
    >
      <Loaded query={calendar} label="Loading the day">
        {({ days }) => {
          const planned = days[0]?.planned ?? [];
          const learnt = days[0]?.learnt ?? [];
          return (
            <>
              <MarginRow note={<b>Planned</b>}>
                {planned.length === 0 ? (
                  <EmptyState title="Nothing planned on this day.">
                    Entries appear here from a drafted plan or when you move one here.
                  </EmptyState>
                ) : (
                  <ul className="m-0 list-none p-0">
                    {planned.map((entry) => (
                      <li key={entry.id ?? `${entry.concept.id}-${entry.pass_no}`}>
                        <RowShell>
                          <EntryLine entry={entry} />
                        </RowShell>
                      </li>
                    ))}
                  </ul>
                )}
              </MarginRow>
              <MarginRow note={<b>Learnt</b>}>
                {learnt.length === 0 ? (
                  <EmptyState title="Nothing was logged on this day.">
                    Topics marked as studied on this day appear here.
                  </EmptyState>
                ) : (
                  <ul className="m-0 list-none p-0">
                    {learnt.map((mark) => (
                      <li key={`${mark.concept.id}-${mark.pass_no}`}>
                        <RowShell>
                          <MarkLine mark={mark} />
                          <span className="text-secondary"> ({VIA_NOTE[mark.via]})</span>
                        </RowShell>
                      </li>
                    ))}
                  </ul>
                )}
              </MarginRow>
            </>
          );
        }}
      </Loaded>
    </Panel>
  );
}

export default function DayView() {
  const { date } = useParams();
  const me = useQuery(meQuery);
  const today = me.data?.today;
  if (!isIsoDay(date)) {
    return (
      <PlanFrame>
        <MarginRow>
          <EmptyState title="That is not a day.">
            Days look like 2026-12-09. <TextLink to="/plan/calendar">Back to the calendar</TextLink>
            .
          </EmptyState>
        </MarginRow>
      </PlanFrame>
    );
  }
  return (
    <PlanFrame
      context={
        <span className="flex flex-wrap gap-4">
          <TextLink to={dayHref(addDays(date, -1))}>Previous day</TextLink>
          <TextLink to={dayHref(addDays(date, 1))}>Next day</TextLink>
          <TextLink to={`/plan/calendar?month=${date.slice(0, 7)}`}>Back to the calendar</TextLink>
        </span>
      }
    >
      {today && <DayLedger day={date} today={today} />}
    </PlanFrame>
  );
}
