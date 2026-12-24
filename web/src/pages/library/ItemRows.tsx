import { Link } from "react-router";
import { api, unwrap, type Schemas } from "../../api/client";
import { keys } from "../../api/keys";
import { useCursorList } from "../../api/useCursorList";
import { displayTitle } from "../../lib/format";
import { itemHref } from "../../lib/links";
import { Badge, Button, EmptyState, MarginRow, ProblemMessage, Skeleton } from "../../ui";
import { itemLabel } from "../../features";

export type RowItem = Schemas["ItemSummary"];

/** One item as a ledger row: marks in the margin, number and excerpt in the content column. */
export function ItemRow({
  item,
  showDocument = false,
  within,
}: {
  item: RowItem;
  showDocument?: boolean;
  /** The concept the list is already about: rows filed directly under it don't repeat it. */
  within?: number | undefined;
}) {
  return (
    <MarginRow note={item.marks !== null ? `${item.marks} marks` : undefined}>
      <div className="item-row">
        <Link to={itemHref(item.id)}>
          {showDocument ? `${item.document.title}, ` : ""}
          {itemLabel(item.kind, item.number)}
        </Link>
        {item.outdated && <Badge kind="outdated" />}
        {item.primary_concept && item.primary_concept.id !== within && (
          <span className="item-row-concept">{displayTitle(item.primary_concept.title)}</span>
        )}
        <p className="item-row-excerpt">{item.excerpt}</p>
      </div>
    </MarginRow>
  );
}

type Filters = { concept?: number; document?: number };

/** A cursor list of the items under a concept or in a document. Place it inside a Panel. */
export function ItemRows({ filters, label }: { filters: Filters; label: string }) {
  const list = useCursorList(keys.items({ ...filters, top_level: true }), (cursor) =>
    unwrap(
      api.GET("/api/items", {
        params: {
          query: {
            concept: filters.concept ?? null,
            document: filters.document ?? null,
            top_level: true,
            cursor: cursor ?? null,
            limit: 50,
          },
        },
      }),
    ),
  );
  if (list.isPending) return <Skeleton label={`Loading ${label}`} variant="rows" />;
  if (list.error) return <ProblemMessage error={list.error} onRetry={list.refetch} />;
  if (list.items.length === 0) return <EmptyState title="No questions here yet" />;
  return (
    <>
      {list.items.map((item) => (
        <ItemRow key={item.id} item={item} within={filters.concept} />
      ))}
      {list.hasMore && (
        <Button busy={list.isFetchingMore} onClick={list.loadMore}>
          Show more
        </Button>
      )}
    </>
  );
}
