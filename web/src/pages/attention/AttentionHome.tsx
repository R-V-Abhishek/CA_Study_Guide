import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useSearchParams } from "react-router";
import { api, invalidate, unwrap, type Schemas } from "../../api/client";
import { keys, STALE_AFTER } from "../../api/keys";
import { useCursorList } from "../../api/useCursorList";
import { ConceptPicker, itemLabel } from "../../features";
import { explainProblems } from "../../lib/copy";
import { formatDateTime, formatNumber } from "../../lib/format";
import { itemHref } from "../../lib/links";
import {
  Button,
  EmptyState,
  MarginRow,
  Page,
  Panel,
  ProblemMessage,
  SelectField,
  Skeleton,
  Tabs,
  useToast,
} from "../../ui";
import { categoryLabel, PAPERS } from "../library/labels";
import { useTagItem } from "../library/useTagItem";

type Kind = Schemas["AttentionList"]["items"][number]["kind"];
type Entry = Schemas["AttentionEntry"];
type Filters = { paper: string; family: string };

const TABS: readonly { id: Kind; label: string; empty: string }[] = [
  { id: "extract", label: "Extract problems", empty: "No extraction problems." },
  { id: "leftover", label: "Leftovers", empty: "No leftovers: every item is filed." },
  { id: "flag", label: "Your flags", empty: "You have no open flags." },
];

function ItemLink({ entry }: { entry: Entry }) {
  const { item } = entry;
  return (
    <Link to={itemHref(item.id)}>
      {item.document.title}, {itemLabel(item.kind, item.number)}
    </Link>
  );
}

function LeftoverActions({ entry }: { entry: Entry }) {
  const [picking, setPicking] = useState(false);
  const tag = useTagItem(() => setPicking(false));
  const guess = entry.best_guess;
  return (
    <div className="row-actions">
      {guess && (
        <Button
          variant="primary"
          size="sm"
          busy={tag.isPending}
          onClick={() => tag.mutate({ itemId: entry.item.id, conceptId: guess.id })}
        >
          Tag as {guess.title}
        </Button>
      )}
      <Button
        size="sm"
        variant="quiet"
        aria-expanded={picking}
        onClick={() => setPicking(!picking)}
      >
        {picking ? "Close the concept picker" : "Choose another concept"}
      </Button>
      {picking && (
        <div className="picker">
          <ConceptPicker
            label={`Tag item ${entry.item.number} with a concept`}
            paper={entry.item.document.paper ?? undefined}
            busy={tag.isPending}
            onPick={(concept) => tag.mutate({ itemId: entry.item.id, conceptId: concept.id })}
          />
        </div>
      )}
    </div>
  );
}

function FlagActions({ flag }: { flag: NonNullable<Entry["flag"]> }) {
  const toast = useToast();
  const resolve = useMutation({
    mutationFn: () =>
      unwrap(
        api.PATCH("/api/flags/{flag_id}", {
          params: { path: { flag_id: flag.id } },
          body: { resolved: true },
        }),
      ),
    onSuccess: async () => {
      await invalidate(STALE_AFTER.content);
      toast.show({ message: "Flag resolved" });
    },
    onError: (error) =>
      toast.show({ message: `Could not resolve: ${error.message}`, tone: "error" }),
  });
  return (
    <div className="row-actions">
      <Button size="sm" busy={resolve.isPending} onClick={() => resolve.mutate()}>
        Resolve flag
      </Button>
    </div>
  );
}

function EntryRow({ entry }: { entry: Entry }) {
  const { item, flag } = entry;
  const note = flag
    ? formatDateTime(flag.created_at)
    : item.document.paper
      ? `Paper ${item.document.paper}`
      : undefined;
  return (
    <MarginRow note={note}>
      <ItemLink entry={entry} />
      <p className="item-row-excerpt">{item.excerpt}</p>
      {entry.kind === "extract" ? (
        <ul className="problem-list">
          {explainProblems(entry.reason).map((problem) => (
            <li key={problem.detail} className="evidence" title={problem.detail}>
              {problem.sentence}
            </li>
          ))}
        </ul>
      ) : (
        <p className="evidence">{flag ? flag.reason : entry.reason}</p>
      )}
      {entry.kind === "leftover" && <LeftoverActions entry={entry} />}
      {entry.kind === "flag" && flag && <FlagActions flag={flag} />}
    </MarginRow>
  );
}

function EntryList({ kind, filters, empty }: { kind: Kind; filters: Filters; empty: string }) {
  const list = useCursorList(keys.attention({ kind, ...filters }), (cursor) =>
    unwrap(
      api.GET("/api/attention", {
        params: {
          query: {
            kind,
            paper: filters.paper ? Number(filters.paper) : null,
            family: filters.family || null,
            cursor: cursor ?? null,
            limit: 50,
          },
        },
      }),
    ),
  );
  if (list.isPending) return <Skeleton label="Loading list" variant="rows" />;
  if (list.error) return <ProblemMessage error={list.error} onRetry={list.refetch} />;
  if (list.items.length === 0) return <EmptyState title={empty} />;
  return (
    <>
      {list.items.map((entry) => (
        <EntryRow key={`${entry.kind}-${entry.flag?.id ?? entry.item.id}`} entry={entry} />
      ))}
      {list.hasMore && (
        <Button busy={list.isFetchingMore} onClick={list.loadMore}>
          Show more
        </Button>
      )}
    </>
  );
}

export function AttentionHome() {
  const [params, setParams] = useSearchParams();
  const tab = TABS.find((t) => t.id === params.get("tab"))?.id ?? "extract";
  const filters: Filters = { paper: params.get("paper") ?? "", family: params.get("family") ?? "" };
  const set = (name: string, value: string) =>
    setParams(
      (current) => {
        const next = new URLSearchParams(current);
        if (value) next.set(name, value);
        else next.delete(name);
        return next;
      },
      { replace: true },
    );
  const status = useQuery({
    queryKey: keys.status(),
    queryFn: () => unwrap(api.GET("/api/status")),
  });
  const counts = useQuery({
    queryKey: keys.attention({ counts: 1, ...filters }),
    queryFn: () =>
      unwrap(
        api.GET("/api/attention", {
          params: {
            query: {
              paper: filters.paper ? Number(filters.paper) : null,
              family: filters.family || null,
              limit: 1,
            },
          },
        }),
      ),
  });
  const categories = Object.keys(status.data?.documents ?? {}).sort();
  return (
    <Page
      title="Content problems"
      context="Items that need a look: extraction problems, items not yet filed under a concept, and your flags."
      actions={<Link to="/attention/sources">Sources and ingest status</Link>}
    >
      <div className="filters">
        <SelectField
          label="Paper"
          name="paper"
          value={filters.paper}
          options={[
            { value: "", label: "All papers" },
            ...PAPERS.map((n) => ({ value: String(n), label: `Paper ${n}` })),
          ]}
          onChange={(value) => set("paper", value)}
        />
        <SelectField
          label="Kind of source"
          name="family"
          value={filters.family}
          options={[
            { value: "", label: "All sources" },
            ...categories.map((c) => ({ value: c, label: categoryLabel(c) })),
          ]}
          onChange={(value) => set("family", value)}
        />
      </div>
      {counts.isError && (
        <ProblemMessage error={counts.error} onRetry={() => void counts.refetch()} />
      )}
      <Tabs
        label="Kinds of attention"
        selected={tab}
        onSelect={(id) => set("tab", id === "extract" ? "" : id)}
        tabs={TABS.map((t) => {
          const n = counts.data?.counts[t.id];
          return {
            id: t.id,
            label: n === undefined ? t.label : `${t.label} (${formatNumber(n)})`,
            panel: (
              <Panel title={t.label}>
                <EntryList kind={t.id} filters={filters} empty={t.empty} />
              </Panel>
            ),
          };
        })}
      />
    </Page>
  );
}
