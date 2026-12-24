/** What the chapter page shows, worked out from a paper's concept tree (U1). */
import type { Schemas } from "../../api/client";

export type TreeNode = Schemas["ConceptNode"];
export type PassNo = Schemas["StudyMark"]["pass_no"];

/** The topics under a node in printed order, each with the unit it sits in (if any). */
export type ChapterTopic = { node: TreeNode; unit: TreeNode | null };

export function topicsUnder(nodes: readonly TreeNode[], root: number): ChapterTopic[] {
  const children = new Map<number, TreeNode[]>();
  for (const node of nodes) {
    if (node.parent_id === null) continue;
    children.set(node.parent_id, [...(children.get(node.parent_id) ?? []), node]);
  }
  const out: ChapterTopic[] = [];
  const visit = (node: TreeNode, unit: TreeNode | null) => {
    const kids = [...(children.get(node.id) ?? [])].sort((a, b) => a.ordinal - b.ordinal);
    if (kids.length === 0) out.push({ node, unit });
    for (const kid of kids) visit(kid, node.kind === "unit" ? node : unit);
  };
  const start = nodes.find((node) => node.id === root);
  if (start) visit(start, null);
  return out;
}

export function isRead(node: TreeNode): boolean {
  const first = node.progress.find((p) => p.pass_no === 1);
  return first !== undefined && first.total > 0 && first.done >= first.total;
}

/** The first pass a topic still needs, or null when all four are done. */
export function nextPass(node: TreeNode): PassNo | null {
  return node.progress.find((p) => p.done < p.total)?.pass_no ?? null;
}

/** The page after which the spread `page`, `page + 1` ends, within the topic. */
export function spread(node: TreeNode, page: number): number[] {
  const end = node.page_end ?? page;
  return page + 1 <= end ? [page, page + 1] : [page];
}
