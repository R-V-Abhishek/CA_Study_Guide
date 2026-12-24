import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api, meQuery, unwrap, type Schemas } from "../../api/client";
import { keys } from "../../api/keys";
import { displayTitle, formatDateTime } from "../../lib/format";
import { practiceHref } from "../../lib/links";
import { Columns, MarginRow, Page, Panel, ProblemMessage, Skeleton } from "../../ui";
import { TimedPapers } from "../mocks/TimedPapers";
import { useCalendar } from "../plan/shared";
import { chapterRows } from "../today/chapterRows";

type WeakArea = Schemas["WeakArea"];

/** Questions on what was planned for today: the first chapter large, the others as a list. */
function FromToday({ today }: { today: string }) {
  const calendar = useCalendar(today, today);
  if (calendar.isPending) return <Skeleton label="Loading today's chapters" variant="rows" />;
  if (calendar.isError)
    return <ProblemMessage error={calendar.error} onRetry={() => void calendar.refetch()} />;
  // One entry per chapter: a chapter read and revised on one day is one set of questions.
  const chapters = [
    ...new Map(
      chapterRows(calendar.data.days[0]?.planned ?? []).map((row) => [row.concept.id, row]),
    ).values(),
  ];
  const [first, ...rest] = chapters;
  const choose = (
    <Link className={first ? "" : "btn btn-primary btn-md"} to="/practice/choose">
      Choose a chapter
    </Link>
  );
  if (!first)
    return (
      <section className="next-up" aria-label="Next questions">
        <h2>Nothing planned today</h2>
        <p>Practise any chapter you like.</p>
        <div className="next-up-actions">{choose}</div>
      </section>
    );
  return (
    <>
      <section className="next-up" aria-label="Next questions">
        <h2>{first.title}</h2>
        <p>Paper {first.concept.paper}, on today&apos;s plan</p>
        <div className="next-up-actions">
          <Link className="btn btn-primary btn-md" to={practiceHref({ concept: first.concept.id })}>
            Start questions
          </Link>
          {choose}
        </div>
      </section>
      {rest.length > 0 && (
        <Panel title="Also from today">
          <ul className="chapter-list" aria-label="Also from today">
            {rest.map((row) => (
              <li key={row.key}>
                <Link
                  className="row-link chapter-list-title"
                  to={practiceHref({ concept: row.concept.id })}
                >
                  {row.title}
                </Link>
                <span className="chapter-list-paper">Paper {row.concept.paper}</span>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </>
  );
}

function WeakAreas() {
  const weak = useQuery({
    queryKey: keys.weakAreas(),
    queryFn: () => unwrap(api.GET("/api/weak-areas", { params: { query: {} } })),
  });
  if (weak.data?.entries.length === 0) return null;
  return (
    <Panel title="Weak areas">
      {weak.isPending ? (
        <Skeleton label="Loading weak areas" variant="rows" />
      ) : weak.isError ? (
        <ProblemMessage error={weak.error} onRetry={() => void weak.refetch()} />
      ) : (
        weak.data.entries.map((area: WeakArea) => (
          <MarginRow key={area.concept.id} note={`Paper ${area.concept.paper}`}>
            <div className="flex flex-wrap items-baseline gap-x-3">
              <span>{displayTitle(area.concept.title)}</span>
              <span className="text-secondary">
                {`(${area.got} got, ${area.partly} partly, ${area.missed} missed of ${area.attempts}; last ${formatDateTime(area.last_attempted)})`}
              </span>
              <Link
                to={practiceHref({ concept: area.concept.id }, "weak")}
                aria-label={`Practise weak questions in ${area.concept.title}`}
              >
                Practise weak questions
              </Link>
            </div>
          </MarginRow>
        ))
      )}
    </Panel>
  );
}

/** `/practice`: questions on today's chapters beside the timed papers. */
export default function PracticeHome() {
  const me = useQuery(meQuery);
  return (
    <Page title="Practice" titleHidden>
      <Columns
        wide="end"
        start={
          <>
            {me.data && <FromToday today={me.data.today} />}
            <WeakAreas />
          </>
        }
        end={
          <Panel title="Timed papers" aside={<Link to="/mocks">Your results</Link>}>
            <TimedPapers />
          </Panel>
        }
      />
    </Page>
  );
}
