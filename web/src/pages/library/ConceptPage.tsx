import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { api, meQuery, unwrap, type Schemas } from "../../api/client";
import { keys } from "../../api/keys";
import { displayTitle } from "../../lib/format";
import {
  chapterHref,
  conceptHref,
  practiceHref,
  sheetHref,
  type ChapterView,
} from "../../lib/links";
import { EmptyState, Icon, Page, Panel, ProblemMessage, Skeleton } from "../../ui";
import { ChapterReader } from "./ChapterReader";
import { isRead, topicsUnder, type ChapterTopic, type TreeNode } from "./chapterModel";
import { ExamRecord } from "./ExamRecord";
import { ItemRows } from "./ItemRows";
import { LinksList } from "./LinksList";
import { Notes } from "./Notes";

type ConceptDetail = Schemas["ConceptDetail"];

function useConcept(id: number) {
  return useQuery({
    queryKey: keys.concept(id),
    queryFn: () =>
      unwrap(api.GET("/api/concepts/{concept_id}", { params: { path: { concept_id: id } } })),
    enabled: Number.isInteger(id),
  });
}

/** The chapter a concept belongs to, or the concept itself for a chapter, module or paper. */
function rootOf(concept: ConceptDetail): Schemas["ConceptRef"] {
  if (concept.kind === "topic" || concept.kind === "unit") {
    const chapter = concept.ancestors.find((ancestor) => ancestor.kind === "chapter");
    if (chapter) return chapter;
  }
  return concept;
}

function TopicList({
  topics,
  current,
  hrefFor,
}: {
  topics: readonly ChapterTopic[];
  current: number;
  hrefFor: (topic: TreeNode) => string;
}) {
  return (
    <ul className="topic-list" aria-label="Topics">
      {topics.map(({ node, unit }, index) => (
        <li key={node.id}>
          {unit && unit !== topics[index - 1]?.unit && (
            <h2 className="topic-unit">{displayTitle(unit.title)}</h2>
          )}
          <Link to={hrefFor(node)} replace aria-current={node.id === current ? "true" : undefined}>
            <span className="topic-tick">
              {isRead(node) && <Icon name="check" label="Read:" />}
            </span>
            <span>{displayTitle(node.title)}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function Questions({ id }: { id: number }) {
  return (
    <Panel
      title="Questions"
      aside={
        <Link className="btn btn-primary btn-md" to={practiceHref({ concept: id })}>
          Practise these
        </Link>
      }
    >
      <ItemRows filters={{ concept: id }} label="questions" />
    </Panel>
  );
}

function NotesView({ id }: { id: number }) {
  const concept = useConcept(id);
  return (
    <>
      <Panel title="Your notes">
        <Notes target={{ concept: id }} />
      </Panel>
      <Panel title="Corrections and updates from ICAI">
        {concept.data && concept.data.links.length > 0 ? (
          <LinksList links={concept.data.links} />
        ) : (
          <EmptyState title="None for this topic" />
        )}
      </Panel>
    </>
  );
}

/** A module or a whole paper: its parts, and every question in it. */
function Collection({ concept }: { concept: ConceptDetail }) {
  return (
    <Page
      title={displayTitle(concept.title)}
      actions={<Link to={`/library?paper=${concept.paper}`}>Paper {concept.paper}</Link>}
    >
      <Panel title="Inside">
        <ul className="chapter-list" aria-label="Inside">
          {concept.children.map((child) => (
            <li key={child.id}>
              <Link className="row-link chapter-list-title" to={conceptHref(child.id)}>
                {displayTitle(child.title)}
              </Link>
              <span className="chapter-list-pages">{child.items} questions</span>
            </li>
          ))}
        </ul>
      </Panel>
      <Questions id={concept.id} />
      <NotesView id={concept.id} />
    </Page>
  );
}

function Chapter({ concept }: { concept: ConceptDetail }) {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const me = useQuery(meQuery);
  const root = rootOf(concept);
  const tree = useQuery({
    queryKey: keys.conceptTree(root.paper),
    queryFn: () =>
      unwrap(api.GET("/api/concepts/tree", { params: { query: { paper: root.paper } } })),
  });
  const title = displayTitle(root.title);
  if (tree.isPending || !me.data)
    return (
      <Page title={title}>
        <Skeleton label="Loading chapter" variant="block" />
      </Page>
    );
  if (tree.isError)
    return (
      <Page title={title}>
        <ProblemMessage error={tree.error} onRetry={() => void tree.refetch()} />
      </Page>
    );
  const topics = topicsUnder(tree.data.nodes, root.id);
  const find = (id: number) => topics.find((topic) => topic.node.id === id);
  // The topic in the address, else the page's own concept (or its first topic), else the first
  // unread one.
  const own = topicsUnder(tree.data.nodes, concept.id)[0]?.node.id;
  const topic =
    find(Number(params.get("topic"))) ??
    (concept.id !== root.id && own !== undefined ? find(own) : undefined) ??
    topics.find(({ node }) => !isRead(node)) ??
    topics[0];
  const readable = topics.some(({ node }) => node.page_start !== null);
  const asked = params.get("view");
  const view: ChapterView =
    asked === "questions" || asked === "notes" ? asked : readable ? "read" : "questions";
  const sheet =
    topic?.unit?.sheet_id ?? tree.data.nodes.find((node) => node.id === root.id)?.sheet_id;
  const whole = view !== "read" && params.get("topic") === null && concept.id === root.id;
  const subject = whole || !topic ? root.id : topic.node.id;
  const next = topic && topics[topics.indexOf(topic) + 1];
  const tab = (id: ChapterView, label: string) => (
    <Link
      to={chapterHref(root.id, { ...(whole || !topic ? {} : { topic: topic.node.id }), view: id })}
      replace
      aria-current={view === id ? "page" : undefined}
    >
      {label}
    </Link>
  );
  return (
    <Page
      title={title}
      context={
        <>
          <Link to={`/library?paper=${root.paper}`}>Paper {root.paper}</Link>
          <ExamRecord paper={root.paper} chapter={root.id} />
        </>
      }
      actions={
        <nav className="view-links" aria-label="Chapter views">
          {readable && tab("read", "Read")}
          {sheet != null && <Link to={sheetHref(sheet)}>Summary</Link>}
          {tab("questions", "Questions")}
          {tab("notes", "Notes")}
        </nav>
      }
    >
      <div className="chapter" data-reading={view === "read" || undefined}>
        <div>
          {view !== "read" && topics.length > 1 && (
            <Link
              className="topic-all"
              to={chapterHref(root.id, { view })}
              replace
              aria-current={whole ? "true" : undefined}
            >
              Whole chapter
            </Link>
          )}
          <TopicList
            topics={topics}
            current={whole ? 0 : (topic?.node.id ?? 0)}
            hrefFor={(node) => chapterHref(root.id, { topic: node.id, view })}
          />
        </div>
        <div className="column">
          {view === "read" && topic && (
            <ChapterReader
              key={topic.node.id}
              topic={topic.node}
              today={me.data.today}
              onNext={next && (() => void navigate(chapterHref(root.id, { topic: next.node.id })))}
            />
          )}
          {view === "questions" && <Questions key={subject} id={subject} />}
          {view === "notes" && <NotesView key={subject} id={subject} />}
        </div>
      </div>
    </Page>
  );
}

/** `/library/concepts/:id`: a chapter (opened at a topic), or a module or paper. */
export function ConceptPage() {
  const id = Number(useParams().id);
  const concept = useConcept(id);
  if (concept.isPending && Number.isInteger(id))
    return (
      <Page title="Study">
        <Skeleton label="Loading chapter" variant="block" />
      </Page>
    );
  if (concept.isError || !concept.data)
    return (
      <Page title="Study">
        <ProblemMessage
          error={concept.error ?? new Error("Not a concept")}
          onRetry={() => void concept.refetch()}
        />
      </Page>
    );
  const collection = concept.data.kind === "paper" || concept.data.kind === "module";
  return collection ? <Collection concept={concept.data} /> : <Chapter concept={concept.data} />;
}
