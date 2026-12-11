import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { api, unwrap, type Schemas } from "../../api/client";
import { keys } from "../../api/keys";
import { useCursorList } from "../../api/useCursorList";
import { ConceptTree } from "../../features";
import { displayTitle, formatDateTime, formatNumber } from "../../lib/format";
import { practiceHref, type PracticeMode } from "../../lib/links";
import {
  Button,
  EmptyState,
  MarginRow,
  Page,
  Panel,
  ProblemMessage,
  SelectField,
  Skeleton,
  Table,
  TextLink,
} from "../../ui";
import {
  attemptLabel,
  hiddenLine,
  MODES,
  modeLabel,
  parseMode,
  splitPractisable,
} from "./practiceLogic";

type DocumentSummary = Schemas["DocumentSummary"];
type WeakArea = Schemas["WeakArea"];

const CATEGORY_FILTER = [
  { value: "", label: "All documents" },
  { value: "question_paper", label: "Question papers" },
  { value: "mtp", label: "MTPs" },
  { value: "rtp", label: "RTPs" },
  { value: "study_material", label: "Study material" },
];

function Documents({ paper, mode }: { paper: number; mode: PracticeMode }) {
  const [category, setCategory] = useState("");
  const list = useCursorList<DocumentSummary>(
    keys.documents({ paper, category: category || undefined, purpose: "practice" }),
    (cursor) =>
      unwrap(
        api.GET("/api/documents", {
          params: {
            query: { paper, category: category || null, cursor: cursor ?? null, limit: 50 },
          },
        }),
      ),
  );
  const { shown, hidden } = splitPractisable(list.items);
  return (
    <Panel title="By document" aside={`Paper ${paper}`}>
      <div className="grid max-w-md gap-4">
        <SelectField
          label="Kind of document"
          name="category"
          value={category}
          options={CATEGORY_FILTER}
          onChange={setCategory}
        />
      </div>
      {list.error !== null && list.error !== undefined ? (
        <ProblemMessage error={list.error} onRetry={list.refetch} />
      ) : list.isPending ? (
        <Skeleton label="Loading documents" variant="rows" />
      ) : list.items.length === 0 ? (
        <EmptyState title="No documents">Nothing matches this paper and kind.</EmptyState>
      ) : (
        <>
          {hidden.length > 0 && <p className="text-secondary">{hiddenLine(hidden)}</p>}
          <Table
            caption="Documents to practise"
            captionHidden
            columns={[
              { key: "document", header: "Document" },
              { key: "attempt", header: "Attempt" },
              { key: "items", header: "Items", align: "end" },
              { key: "action", header: "Practise" },
            ]}
            rows={shown.map((doc) => ({
              key: doc.id,
              cells: {
                document: doc.title,
                attempt: doc.attempt ? attemptLabel(doc.attempt) : "",
                items: formatNumber(doc.items),
                action: (
                  <TextLink to={practiceHref({ document: doc.id }, mode)} quiet>
                    <span aria-hidden="true">Practise</span>
                    <span className="sr-only">Practise {doc.title}</span>
                  </TextLink>
                ),
              },
            }))}
            empty="Every matching document has no extracted questions."
          />
          {list.hasMore && (
            <div>
              <Button onClick={list.loadMore} busy={list.isFetchingMore}>
                Show more documents
              </Button>
            </div>
          )}
        </>
      )}
    </Panel>
  );
}

function WeakAreas() {
  const weak = useQuery({
    queryKey: keys.weakAreas(),
    queryFn: () => unwrap(api.GET("/api/weak-areas", { params: { query: {} } })),
  });
  return (
    <Panel title="Weak areas" aside="Concepts where your answers go wrong most">
      {weak.isPending ? (
        <Skeleton label="Loading weak areas" variant="rows" />
      ) : weak.isError ? (
        <ProblemMessage error={weak.error} onRetry={() => void weak.refetch()} />
      ) : weak.data.entries.length === 0 ? (
        <EmptyState title="No weak areas yet">
          Practise some questions and the concepts you miss will appear here.
        </EmptyState>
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

function Chooser() {
  const papers = useQuery({
    queryKey: keys.papers(),
    queryFn: () => unwrap(api.GET("/api/papers")),
  });
  const [chosen, setChosen] = useState("");
  const [mode, setMode] = useState<PracticeMode>("unattempted");
  if (papers.isPending) return <Skeleton label="Loading papers" variant="rows" />;
  if (papers.isError)
    return <ProblemMessage error={papers.error} onRetry={() => void papers.refetch()} />;
  const current = papers.data.find((p) => String(p.paper) === chosen) ?? papers.data[0];
  if (!current)
    return <EmptyState title="No papers">There are no papers to practise yet.</EmptyState>;
  return (
    <>
      <Panel title="By topic" aside={modeLabel(mode)}>
        <div className="grid max-w-2xl gap-4 sm:grid-cols-2">
          <SelectField
            label="Paper"
            name="paper"
            value={String(current.paper)}
            options={papers.data.map((p) => ({
              value: String(p.paper),
              label: `Paper ${p.paper}: ${p.title}`,
            }))}
            onChange={setChosen}
          />
          <SelectField
            label="Which questions"
            name="mode"
            value={mode}
            options={MODES}
            onChange={(value) => setMode(parseMode(value))}
          />
        </div>
        <p>
          <Link to={practiceHref({ concept: current.concept_id }, mode)}>
            Practise all of Paper {current.paper}
          </Link>
        </p>
        <p className="text-secondary">Or open a chapter below and practise one topic.</p>
        <ConceptTree
          key={current.paper}
          paper={current.paper}
          label={`Paper ${current.paper} chapters`}
          rowActions={(node) => (
            <TextLink to={practiceHref({ concept: node.id }, mode)} quiet>
              Practise
            </TextLink>
          )}
        />
      </Panel>
      <Documents key={current.paper} paper={current.paper} mode={mode} />
    </>
  );
}

/** `/practice`: choose a paper, then a concept or a document, and which questions to take. */
export default function PracticeHome() {
  return (
    <Page
      title="Practice"
      context="Questions are scored for you when they are multiple choice, and graded by you when they are not."
    >
      <Chooser />
      <WeakAreas />
    </Page>
  );
}
