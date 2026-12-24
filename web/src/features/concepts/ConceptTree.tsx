import { useQuery } from "@tanstack/react-query";
import { useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { api, unwrap, type Schemas } from "../../api/client";
import { keys } from "../../api/keys";
import { displayTitle } from "../../lib/format";
import { conceptHref, sheetHref } from "../../lib/links";
import { EmptyState, ProblemMessage, ProgressFraction, Skeleton, Tree, TreeRow } from "../../ui";

export type ConceptNode = Schemas["ConceptNode"];

/** What the two figure columns count (R10): first-read progress and the ICAI weightage share. */
const COLUMNS = { progress: "Topics studied", aside: "Exam weight" };

export type ConceptTreeProps = {
  paper: number;
  /** Accessible name of the tree, e.g. "Paper 2 chapters". */
  label: string;
  /** Controls at the end of a row, e.g. lane C's "Mark as studied". */
  rowActions?: (node: ConceptNode) => ReactNode;
  /** The row's margin note; defaults to none. */
  rowMargin?: (node: ConceptNode) => ReactNode;
  /** Where a row's title links; defaults to the library's concept page, null for plain text. */
  titleHref?: (node: ConceptNode) => string | null;
  /** Which pass the progress fraction counts (1 = first read). */
  pass?: 1 | 2 | 3 | 4;
  /** Shows a paper's chapters straight away by opening its modules, whose names say little. */
  openModules?: boolean;
  /** Rows expanded on first render, e.g. a concept's ancestors when opened at it. */
  initiallyExpanded?: readonly number[];
};

/**
 * One paper's concept tree from `/concepts/tree` (F1/F2 contract 4): collapsed by default and
 * rendering only expanded rows (U8), each with its progress fraction and weightage share.
 * Owned by F1 lane A; Library and lane C's Topics page both use it.
 */
export function ConceptTree({
  paper,
  label,
  rowActions,
  rowMargin,
  titleHref = (node) => conceptHref(node.id),
  pass = 1,
  openModules = false,
  initiallyExpanded = [],
}: ConceptTreeProps) {
  const tree = useQuery({
    queryKey: keys.conceptTree(paper),
    queryFn: () => unwrap(api.GET("/api/concepts/tree", { params: { query: { paper } } })),
  });
  const [initial] = useState<ReadonlySet<number>>(() => new Set(initiallyExpanded));
  // Rows the reader has switched away from their first state.
  const [toggled, setToggled] = useState<ReadonlySet<number>>(new Set());
  const isOpen = (node: ConceptNode) =>
    (initial.has(node.id) || (openModules && node.kind === "module")) !== toggled.has(node.id);
  const children = useMemo(() => {
    const map = new Map<number | null, ConceptNode[]>();
    for (const node of tree.data?.nodes ?? []) {
      const list = map.get(node.parent_id) ?? [];
      list.push(node);
      map.set(node.parent_id, list);
    }
    for (const list of map.values()) list.sort((a, b) => a.ordinal - b.ordinal);
    return map;
  }, [tree.data]);

  if (tree.isPending) return <Skeleton label={`Loading ${label}`} variant="rows" />;
  if (tree.isError)
    return <ProblemMessage error={tree.error} onRetry={() => void tree.refetch()} />;

  const toggle = (id: number) =>
    setToggled((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  // The paper node is the root; its children are the top rows.
  const roots = (children.get(null) ?? []).flatMap((root) =>
    root.kind === "paper" ? (children.get(root.id) ?? []) : [root],
  );
  const row = (node: ConceptNode, level: number): ReactNode => {
    const kids = children.get(node.id) ?? [];
    const progress = node.progress.find((p) => p.pass_no === pass);
    const href = titleHref(node);
    return (
      <TreeRow
        key={node.id}
        name={displayTitle(node.title)}
        title={href ? <Link to={href}>{displayTitle(node.title)}</Link> : displayTitle(node.title)}
        level={level}
        {...(kids.length ? { expanded: isOpen(node), onToggle: () => toggle(node.id) } : {})}
        margin={rowMargin?.(node)}
        progress={
          progress && <ProgressFraction done={progress.done} total={progress.total} unit="topics" />
        }
        aside={node.weightage?.share ? `${node.weightage.share}%` : undefined}
        badges={
          <>
            {node.sheet_id != null && (
              <Link className="tree-count" to={sheetHref(node.sheet_id)}>
                Summary<span className="sr-only"> for {displayTitle(node.title)}</span>
              </Link>
            )}
            {node.items > 0 && (
              <span className="tree-count">
                {node.items} {node.items === 1 ? "question" : "questions"}
              </span>
            )}
          </>
        }
        actions={rowActions?.(node)}
      >
        {kids.length > 0 && isOpen(node) ? kids.map((kid) => row(kid, level + 1)) : null}
      </TreeRow>
    );
  };
  if (roots.length === 0) {
    return <EmptyState title="No topics yet">This paper has no concepts loaded.</EmptyState>;
  }
  return (
    <Tree label={label} columns={COLUMNS}>
      {roots.map((node) => row(node, 0))}
    </Tree>
  );
}
