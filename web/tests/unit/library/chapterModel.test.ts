import { describe, expect, it } from "vitest";
import {
  isRead,
  nextPass,
  spread,
  topicsUnder,
  type TreeNode,
} from "../../../src/pages/library/chapterModel";

const node = (id: number, parent: number | null, over: Partial<TreeNode> = {}): TreeNode => ({
  id,
  parent_id: parent,
  path: String(id),
  kind: "topic",
  title: `T${id}`,
  ordinal: id,
  depth: 1,
  paper: 1,
  document_id: 1,
  page_start: 4,
  page_end: 6,
  weightage: null,
  items: 0,
  sheet_id: null,
  progress: [1, 2, 3, 4].map((n) => ({ pass_no: n as 1 | 2 | 3 | 4, done: 0, total: 1 })),
  ...over,
});

describe("topicsUnder", () => {
  it("lists the leaves in printed order, with their unit", () => {
    const nodes = [
      node(1, null, { kind: "chapter" }),
      node(3, 1, { kind: "unit" }),
      node(2, 1),
      node(5, 3),
      node(4, 3),
    ];
    expect(topicsUnder(nodes, 1).map((t) => [t.node.id, t.unit?.id ?? null])).toEqual([
      [2, null],
      [4, 3],
      [5, 3],
    ]);
  });
  it("a chapter with no topics is its own topic", () => {
    expect(topicsUnder([node(1, null, { kind: "chapter" })], 1)).toHaveLength(1);
  });
});

it("spread never runs past the topic's last page", () => {
  expect(spread(node(1, null), 4)).toEqual([4, 5]);
  expect(spread(node(1, null), 6)).toEqual([6]);
});

it("read and the next pass follow the progress figures", () => {
  const read = node(1, null);
  read.progress[0]!.done = 1;
  expect(isRead(read)).toBe(true);
  expect(nextPass(read)).toBe(2);
  expect(isRead(node(2, null))).toBe(false);
  expect(nextPass(node(2, null))).toBe(1);
});
