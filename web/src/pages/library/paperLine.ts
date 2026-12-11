import { formatNumber } from "../../lib/format";

type Kind = "paper" | "module" | "chapter" | "unit" | "topic";

function plural(count: number, noun: string): string {
  return `${formatNumber(count)} ${noun}${count === 1 ? "" : "s"}`;
}

/**
 * The line over a paper's tree, counting what the tree lists (R10): "5 modules, 17 chapters,
 * 2,551 items" when the top rows are modules, "15 chapters, 1,688 items" when they are chapters.
 */
export function paperLine(nodes: readonly { kind: Kind }[], items: number): string {
  const count = (kind: Kind) => nodes.filter((n) => n.kind === kind).length;
  const modules = count("module");
  const parts = modules > 0 ? [plural(modules, "module")] : [];
  parts.push(plural(count("chapter"), "chapter"), plural(items, "item"));
  return parts.join(", ");
}
