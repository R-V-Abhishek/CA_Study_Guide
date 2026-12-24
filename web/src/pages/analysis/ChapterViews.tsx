import type { ReactNode } from "react";
import type { Schemas } from "../../api/client";
import { displayTitle, formatNumber } from "../../lib/format";
import { conceptHref } from "../../lib/links";
import { EmptyState, Table, TextLink, type TableColumn, type TableRow } from "../../ui";
import { attemptLabel, chaptersForHalf, heatLevel, marksText, trendText } from "./analysisLogic";

type ChapterAnalysis = Schemas["ChapterAnalysis"];
type ChapterStats = Schemas["ChapterStats"];

/** P6 has no chapter structure (O4): its views say so instead of showing an empty table. */
export function NoChapters({ paper }: { paper: number }) {
  return (
    <EmptyState title={`Paper ${paper} has no chapter view.`}>
      Its cases draw on several papers, so a chapter table would mislead. The slot map shows which
      source papers each case draws on.
    </EmptyState>
  );
}

function ChapterLink({ stats }: { stats: ChapterStats }) {
  return (
    <TextLink to={conceptHref(stats.chapter.id)}>{displayTitle(stats.chapter.title)}</TextLink>
  );
}

function lastAsked(stats: ChapterStats): string {
  if (stats.last_asked === null) return "never";
  const since = stats.attempts_since ?? 0;
  return `${attemptLabel(stats.last_asked)}${since > 0 ? `, ${since} ${since === 1 ? "attempt" : "attempts"} ago` : ""}`;
}

/** The table's main point in a sentence: how few chapters carry half the marks. */
function Headline({ chapters }: { chapters: readonly ChapterStats[] }) {
  const half = chaptersForHalf(chapters.map((c) => Number(c.mean_marks)));
  if (half === 0) return null;
  return (
    <p className="analysis-headline">
      {half === 1
        ? `One chapter of ${chapters.length} carries`
        : `${half} of ${chapters.length} chapters carry`}{" "}
      half the marks.
    </p>
  );
}

/** Analysis 2: chapter by attempt, with asked k of n, mean, last asked and trend. */
export function Heatmap({ data }: { data: ChapterAnalysis }) {
  if (!data.chapter_level) return <NoChapters paper={data.paper} />;
  const max = Math.max(
    0,
    ...data.chapters.flatMap((c) => c.per_attempt.map((p) => Number(p.marks))),
  );
  const columns: TableColumn<string>[] = [
    { key: "chapter", header: "Chapter" },
    { key: "asked", header: "Asked", align: "end" },
    { key: "mean", header: "Average marks", align: "end" },
    ...data.attempts.map((a) => ({
      key: `a:${a.attempt}`,
      header: attemptLabel(a.attempt),
      align: "end" as const,
    })),
    { key: "last", header: "Last asked" },
    { key: "trend", header: "Trend" },
  ];
  const rows: TableRow<string>[] = data.chapters.map((c) => ({
    key: c.chapter.id,
    cells: {
      chapter: <ChapterLink stats={c} />,
      asked: `${c.asked} of ${c.n}`,
      mean: formatNumber(c.mean_marks, 1),
      last: lastAsked(c),
      trend: trendText(c.trend),
      ...Object.fromEntries(
        data.attempts.map((a) => {
          const marks = c.per_attempt.find((p) => p.attempt === a.attempt);
          const value = marks ? Number(marks.marks) : 0;
          return [
            `a:${a.attempt}`,
            <span key={a.attempt} className="heat" data-heat={heatLevel(value, max)}>
              {value > 0 ? marksText(value) : ""}
              {marks && Number(marks.either_marks) > 0 && (
                <span className="text-margin" title="includes marks from an OR alternative">
                  *
                </span>
              )}
            </span>,
          ];
        }),
      ),
    },
  }));
  return (
    <>
      <Headline chapters={data.chapters} />
      <Table
        caption={`Paper ${data.paper}: marks per chapter in each attempt`}
        captionHidden
        columns={columns}
        rows={rows}
        empty="No chapters analysed."
      />
      <p className="analysis-basis text-secondary">
        Marks in each exam. OR alternatives are counted once, and * marks a share that came through
        an OR. A trend needs at least 4 exams.
        {data.unattributed_marks !== "0" &&
          Number(data.unattributed_marks) > 0 &&
          ` ${marksText(data.unattributed_marks)} marks are not attributed to any chapter.`}
      </p>
    </>
  );
}

/** Analysis 3: observed mark share against ICAI's declared section range. */
export function Declared({ data }: { data: ChapterAnalysis }) {
  if (!data.chapter_level) return <NoChapters paper={data.paper} />;
  return (
    <>
      <Table
        caption={`Paper ${data.paper}: observed share against ICAI's declared range, by section`}
        captionHidden
        columns={[
          { key: "section", header: "Section" },
          { key: "declared", header: "Declared range", align: "end" },
          { key: "observed", header: "Observed share", align: "end" },
          { key: "status", header: "" },
        ]}
        rows={data.sections.map((s) => ({
          key: s.section,
          cells: {
            section: s.section,
            declared: `${formatNumber(s.low, 0)}% to ${formatNumber(s.high, 0)}%`,
            observed: `${formatNumber(s.observed, 1)}%`,
            status: s.outside ? (
              <strong className="text-margin">
                {Number(s.observed) > Number(s.high) ? "above the range" : "below the range"}
              </strong>
            ) : (
              <span className="text-secondary">within</span>
            ),
          },
        }))}
        empty="No declared ranges for this paper."
      />
      <p className="text-secondary">
        Observed share is the mean share of attributed marks across the attempts held.
      </p>
    </>
  );
}

function pagesCell(stats: ChapterStats): ReactNode {
  return stats.study_pages === null ? "" : formatNumber(stats.study_pages);
}

/** Analysis 4: ABC classes under the disclosed rule, with marks per study page. */
export function Abc({ data }: { data: ChapterAnalysis }) {
  if (!data.chapter_level) return <NoChapters paper={data.paper} />;
  return (
    <>
      <p>
        <strong>Rule.</strong> {data.abc_rule}
      </p>
      <Table
        caption={`Paper ${data.paper}: chapters by class, mean marks and marks per study page`}
        captionHidden
        columns={[
          { key: "chapter", header: "Chapter" },
          { key: "abc", header: "Class" },
          { key: "mean", header: "Mean marks", align: "end" },
          { key: "pages", header: "Study pages", align: "end" },
          { key: "mpp", header: "Marks per page", align: "end" },
        ]}
        rows={data.chapters.map((c) => ({
          key: c.chapter.id,
          cells: {
            chapter: <ChapterLink stats={c} />,
            abc: <strong>{c.abc}</strong>,
            mean: formatNumber(c.mean_marks, 1),
            pages: pagesCell(c),
            mpp: c.marks_per_page === null ? "" : formatNumber(c.marks_per_page, 2),
          },
        }))}
        empty="No chapters analysed."
      />
    </>
  );
}

/** Analysis 6: MCQ against descriptive marks, and the sizes of the parts asked. */
export function TypeMix({ data }: { data: ChapterAnalysis }) {
  if (!data.chapter_level) return <NoChapters paper={data.paper} />;
  return (
    <Table
      caption={`Paper ${data.paper}: question type mix and part sizes by chapter`}
      captionHidden
      columns={[
        { key: "chapter", header: "Chapter" },
        { key: "mcq", header: "MCQ marks", align: "end" },
        { key: "desc", header: "Descriptive marks", align: "end" },
        { key: "sizes", header: "Part sizes seen" },
      ]}
      rows={data.chapters.map((c) => ({
        key: c.chapter.id,
        cells: {
          chapter: <ChapterLink stats={c} />,
          mcq: marksText(c.type_mix.mcq_marks),
          desc: marksText(c.type_mix.descriptive_marks),
          sizes:
            c.type_mix.part_sizes.length === 0
              ? ""
              : c.type_mix.part_sizes.map((s) => marksText(s)).join(", "),
        },
      }))}
      empty="No chapters analysed."
    />
  );
}

/** Analysis 7: marks a student who skipped a chapter lost in each past attempt. */
export function SkipRisk({ data }: { data: ChapterAnalysis }) {
  if (!data.chapter_level) return <NoChapters paper={data.paper} />;
  const columns: TableColumn<string>[] = [
    { key: "chapter", header: "Chapter" },
    ...data.attempts.map((a) => ({
      key: `a:${a.attempt}`,
      header: attemptLabel(a.attempt),
      align: "end" as const,
    })),
  ];
  return (
    <>
      <p className="text-secondary">
        Marks a student who skipped the chapter would have lost in each past attempt, after using
        the paper&apos;s choices to the best advantage. Zero means the choices covered it. This is
        history, not advice to skip.
      </p>
      <Table
        caption={`Paper ${data.paper}: marks lost by skipping each chapter`}
        captionHidden
        columns={columns}
        rows={data.chapters.map((c) => ({
          key: c.chapter.id,
          cells: {
            chapter: <ChapterLink stats={c} />,
            ...Object.fromEntries(
              data.attempts.map((a) => {
                const risk = c.skip_risk.find((r) => r.attempt === a.attempt);
                return [`a:${a.attempt}`, risk ? marksText(risk.marks_lost) : ""];
              }),
            ),
          },
        }))}
        empty="No chapters analysed."
      />
    </>
  );
}
