import { useState } from "react";
import { Link, Navigate, Route, Routes, useParams, useSearchParams } from "react-router";
import type { Schemas } from "../../api/client";
import { displayTitle } from "../../lib/format";
import { analysisHref, type AnalysisView } from "../../lib/links";
import { PAPER_SHORT } from "../../lib/papers";
import {
  Button,
  Columns,
  EmptyState,
  Page,
  Panel,
  SelectField,
  Tabs,
  type TabItem,
} from "../../ui";
import { AnalysisLoaded } from "./AnalysisLoaded";
import { HISTORY_NOTE } from "./analysisLogic";
import { Abc, Declared, Heatmap, SkipRisk, TypeMix } from "./ChapterViews";
import { CommentBody, commentWhere } from "./Comments";
import { PassPanel } from "./PassPanel";
import { Overlap, Provisions } from "./ProvisionViews";
import {
  useChapterComments,
  useChapters,
  useOverlap,
  useProvisions,
  useRisk,
  useSlots,
} from "./queries";
import { Coverage, RiskList, WorthNext } from "./RiskViews";
import { SlotGrid } from "./SlotGrid";

type ChapterAnalysis = Schemas["ChapterAnalysis"];

const PAPERS = [1, 2, 3, 4, 5, 6] as const;
const PAPER_SENTENCE = "What past CA Final exams asked, and how often.";

/** Most useful first. The ids are in saved addresses, so they stay. */
const VIEWS: readonly { id: AnalysisView; label: string }[] = [
  { id: "heatmap", label: "Marks by chapter" },
  { id: "slots", label: "Question by question" },
  { id: "types", label: "MCQ or written" },
  { id: "mistakes", label: "Common mistakes" },
  { id: "abc", label: "Priority" },
  { id: "skip", label: "Cost of skipping" },
  { id: "provisions", label: "Sections asked" },
  { id: "declared", label: "ICAI weightage" },
  { id: "overlap", label: "RTP and MTP" },
];

function PaperLinks({ current, view }: { current: number; view: AnalysisView }) {
  return (
    <nav className="view-links" aria-label="Papers">
      {PAPERS.map((paper) => (
        <Link
          key={paper}
          to={analysisHref(paper, view)}
          aria-current={current === paper ? "page" : undefined}
        >
          {PAPER_SHORT[paper]}
        </Link>
      ))}
    </nav>
  );
}

/** Chapters with common mistakes: the picker and the comments linked to the chosen chapter. */
function Mistakes({ paper }: { paper: number }) {
  const chapters = useChapters(paper);
  const [chosen, setChosen] = useState<string | null>(null);
  const list = chapters.data?.chapters ?? [];
  const chapterId =
    chosen === null ? (list.find((c) => c.comments > 0)?.chapter.id ?? null) : Number(chosen);
  const comments = useChapterComments(paper, chapterId);
  if (chapters.data && !chapters.data.chapter_level) {
    return (
      <EmptyState title={`Paper ${paper} has no chapter view.`}>
        Examiner&apos;s comments are listed beside each question in the library.
      </EmptyState>
    );
  }
  return (
    <>
      <AnalysisLoaded query={chapters} label="Loading chapters" basisHidden>
        {(data: ChapterAnalysis) => (
          <div className="analysis-picker">
            <SelectField
              label="Chapter"
              name="chapter"
              value={chapterId === null ? "" : String(chapterId)}
              onChange={setChosen}
              options={data.chapters.map((c) => ({
                value: String(c.chapter.id),
                label: `${displayTitle(c.chapter.title)} (${c.comments})`,
              }))}
              hint="The number is how many examiner's comments are linked to this chapter's questions."
            />
          </div>
        )}
      </AnalysisLoaded>
      {chapterId !== null && (
        <AnalysisLoaded
          query={comments}
          label="Loading comments"
          basisLast
          isEmpty={(d) => d.comments.length === 0}
          emptyText="No examiner's comments are linked to this chapter."
        >
          {(data) => (
            <ul className="comment-list" aria-label="Examiner's comments">
              {data.comments.map((comment) => (
                <li key={comment.id}>
                  <span className="comment-list-where">{commentWhere(comment)}</span>
                  <CommentBody comment={comment} />
                </li>
              ))}
            </ul>
          )}
        </AnalysisLoaded>
      )}
    </>
  );
}

function ChapterTab({
  paper,
  render,
}: {
  paper: number;
  render: (data: ChapterAnalysis) => React.ReactNode;
}) {
  const query = useChapters(paper);
  return (
    <AnalysisLoaded query={query} label="Loading chapters" basisLast>
      {render}
    </AnalysisLoaded>
  );
}

function Slots({ paper }: { paper: number }) {
  const query = useSlots(paper);
  return (
    <AnalysisLoaded query={query} label="Loading questions" basisLast>
      {(data) => <SlotGrid data={data} />}
    </AnalysisLoaded>
  );
}

function ProvisionsTab({ paper }: { paper: number }) {
  const query = useProvisions(paper);
  return (
    <AnalysisLoaded query={query} label="Loading provisions" basisLast>
      {(data) => <Provisions data={data} />}
    </AnalysisLoaded>
  );
}

function OverlapTab({ paper }: { paper: number }) {
  const query = useOverlap(paper);
  return (
    <AnalysisLoaded query={query} label="Loading RTP and MTP coverage" basisLast>
      {(data) => <Overlap data={data} />}
    </AnalysisLoaded>
  );
}

function panelFor(view: AnalysisView, paper: number) {
  switch (view) {
    case "slots":
      return <Slots paper={paper} />;
    case "heatmap":
      return <ChapterTab paper={paper} render={(d) => <Heatmap data={d} />} />;
    case "declared":
      return <ChapterTab paper={paper} render={(d) => <Declared data={d} />} />;
    case "abc":
      return <ChapterTab paper={paper} render={(d) => <Abc data={d} />} />;
    case "types":
      return <ChapterTab paper={paper} render={(d) => <TypeMix data={d} />} />;
    case "skip":
      return <ChapterTab paper={paper} render={(d) => <SkipRisk data={d} />} />;
    case "provisions":
      return <ProvisionsTab paper={paper} />;
    case "overlap":
      return <OverlapTab paper={paper} />;
    case "mistakes":
      return <Mistakes paper={paper} />;
  }
}

function PaperAnalysis() {
  const paper = Number(useParams().paper);
  const [params, setParams] = useSearchParams();
  const requested = params.get("view");
  const view = VIEWS.find((v) => v.id === requested)?.id ?? "heatmap";
  if (!Number.isInteger(paper) || paper < 1 || paper > 6)
    return <Navigate to="/analysis" replace />;
  // Only the selected tab's panel is built, so one request is made per view.
  const tabs: TabItem[] = VIEWS.map((v) => ({
    id: v.id,
    label: v.label,
    panel: v.id === view ? panelFor(v.id, paper) : null,
  }));
  return (
    <Page
      title={`Exam patterns: ${PAPER_SHORT[paper]}`}
      context={`${PAPER_SENTENCE} ${HISTORY_NOTE}`}
      actions={<PaperLinks current={paper} view={view} />}
    >
      <div className="analysis-tabs-wrap">
        <Tabs
          label="Analysis views"
          tabs={tabs}
          selected={view}
          onSelect={(id) => setParams({ view: id }, { replace: true })}
        />
      </div>
    </Page>
  );
}

function ProgressHome() {
  const query = useRisk();
  const [full, setFull] = useState(false);
  const built = query.data && query.data.generated_at !== null ? query.data : null;
  return (
    <Page title="Progress" actions={<Link to="/plan/calendar">Open calendar</Link>}>
      <AnalysisLoaded query={query} label="Loading progress" basisLast>
        {(data) => (
          <Columns
            start={
              <Panel title="Marks covered">
                <Coverage data={data} />
              </Panel>
            }
            end={
              <Panel title="Worth the most marks next">
                <WorthNext data={data} />
              </Panel>
            }
          />
        )}
      </AnalysisLoaded>
      <p>
        <Button size="sm" variant="quiet" aria-expanded={full} onClick={() => setFull(!full)}>
          {full ? "Hide details" : "Show details"}
        </Button>
      </p>
      {full && <PassPanel />}
      {full && built && <RiskList data={built} />}
    </Page>
  );
}

/** `/analysis` (marks covered, and what to study next) and `/analysis/:paper?view=` (that paper's analyses). */
export default function AnalysisPage() {
  return (
    <Routes>
      <Route index element={<ProgressHome />} />
      <Route path=":paper" element={<PaperAnalysis />} />
      <Route path="*" element={<Navigate to="/analysis" replace />} />
    </Routes>
  );
}
