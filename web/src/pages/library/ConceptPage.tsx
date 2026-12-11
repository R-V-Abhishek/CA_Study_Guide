import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";
import { api, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { displayTitle } from "../../lib/format";
import { conceptHref, practiceHref } from "../../lib/links";
import {
  EmptyState,
  MarginRow,
  Page,
  Panel,
  ProblemMessage,
  ProgressFraction,
  Skeleton,
} from "../../ui";
import { ItemRows } from "./ItemRows";
import { LinksList } from "./LinksList";
import { Notes } from "./Notes";

export function ConceptPage() {
  const id = Number(useParams().id);
  const concept = useQuery({
    queryKey: keys.concept(id),
    queryFn: () =>
      unwrap(api.GET("/api/concepts/{concept_id}", { params: { path: { concept_id: id } } })),
    enabled: Number.isInteger(id),
  });
  if (concept.isPending && Number.isInteger(id))
    return (
      <Page title="Library">
        <Skeleton label="Loading concept" variant="rows" />
      </Page>
    );
  if (concept.isError || !concept.data)
    return (
      <Page title="Library">
        <ProblemMessage
          error={concept.error ?? new Error("Not a concept")}
          onRetry={() => void concept.refetch()}
        />
      </Page>
    );
  const c = concept.data;
  const first = c.progress.find((p) => p.pass_no === 1);
  return (
    <Page
      title={displayTitle(c.title)}
      margin={c.path}
      context={
        <nav aria-label="Breadcrumb">
          <Link to="/library">Library</Link>
          {c.ancestors.map((a) => (
            <span key={a.id}>
              {" / "}
              <Link to={conceptHref(a.id)}>{displayTitle(a.title)}</Link>
            </span>
          ))}
        </nav>
      }
      actions={<Link to={practiceHref({ concept: c.id })}>Practise this topic</Link>}
    >
      <Panel
        title="Items"
        aside={
          <>
            {c.items} {c.items === 1 ? "item" : "items"}
            {first && (
              <>
                {", read "}
                <ProgressFraction done={first.done} total={first.total} unit="topics" />
              </>
            )}
            {c.weightage?.share ? `, ${c.weightage.share}% of the paper` : ""}
          </>
        }
      >
        <ItemRows filters={{ concept: c.id }} label="items" />
      </Panel>
      {c.children.length > 0 && (
        <Panel title="Inside this topic">
          {c.children.map((child) => (
            <MarginRow key={child.id} note={child.path}>
              <Link to={conceptHref(child.id)}>{displayTitle(child.title)}</Link>{" "}
              <span className="item-row-concept">{child.items} items</span>
            </MarginRow>
          ))}
        </Panel>
      )}
      <Panel title="Corrigenda and updates">
        {c.links.length > 0 ? (
          <LinksList links={c.links} />
        ) : (
          <EmptyState title="None recorded for this topic" />
        )}
      </Panel>
      <Panel title="Your notes">
        <Notes target={{ concept: c.id }} />
      </Panel>
    </Page>
  );
}
