/**
 * The block bodies of sheet `format_version` 1 (docs/stages/R1-plan.md, contract 2). The API
 * types `body` as an open object and validates it per kind when the sheet is loaded, so these
 * are the documented shapes, narrowed by `kind`.
 */
type Cite = { document_id: number; page: number };

export type FlowNode = { id: string; text: string; edge?: string; children?: FlowNode[] };

export type BlockBody =
  | {
      kind: "terms";
      label: string;
      terms: { term: string; definition: string; cites?: Cite[] }[];
    }
  | {
      kind: "table";
      caption: string;
      row_header: string;
      columns: string[];
      rows: { label: string; cells: string[] }[];
    }
  | { kind: "flow"; label: string; layout: "row" | "tree" | "decision"; steps: FlowNode[] }
  | {
      kind: "formula";
      label: string;
      tex: string;
      mathml?: string;
      where: { symbol: string; meaning: string }[];
    }
  | {
      kind: "example";
      title: string;
      given: string;
      grid?: { columns: string[]; rows: string[][] } | null;
      steps: string[];
      answer: string;
    }
  | {
      kind: "entries";
      caption: string;
      lines: { side: "dr" | "cr"; account: string; amount?: string | null }[];
      narration?: string | null;
    }
  | { kind: "key_idea"; text: string }
  | { kind: "pitfall"; text: string }
  | { kind: "hook"; text: string }
  | { kind: "memory_aid"; form: "mnemonic" | "analogy"; text: string; encodes: string }
  | { kind: "printed"; printed: string; standard: string };

/** Attach the block's `kind` to its body, which the API serves without it. */
export function typedBody(kind: BlockBody["kind"], body: Record<string, unknown>): BlockBody {
  return { ...body, kind } as BlockBody;
}
