import type { ReactNode } from "react";
import type { SheetBlockOut, SheetCiteOut } from "../../api/sheets";
import { itemHref } from "../../lib/links";
import {
  Button,
  ComparisonTable,
  Entries,
  ExamHook,
  Flow,
  Formula,
  KeyIdea,
  MemoryAid,
  Pitfall,
  Printed,
  SheetBlock,
  SourceCite,
  TermGrid,
  TextLink,
  WorkedExample,
  richText,
} from "../../ui";
import { typedBody, type BlockBody, type FlowNode } from "./bodies";
import { sanitizeMathml } from "./mathml";
import { texText } from "./texText";

/** What a block needs from the sheet around it. */
export type BlockContext = {
  recall: boolean;
  openCite: (documentId: number, page: number) => void;
  flag: (block: SheetBlockOut, title: string) => void;
  /** Exam question labels by item id, for the hook's links. */
  questions: ReadonlyMap<number, string>;
  /** The "Examiner said" anchors that exist on the page, by comment id. */
  commentAnchors: ReadonlySet<number>;
  /** Block titles by their number in the sheet ("1.2"), which memory aids refer to. */
  blockTitles: ReadonlyMap<string, string>;
};

/** The printed folio when the API has one, else the file page. */
export function citeLabel(cite: SheetCiteOut): string {
  return cite.folio ? `p. ${cite.folio}` : `p. ${cite.page} of the file`;
}

export function Cites({
  cites,
  openCite,
  ends = false,
}: {
  cites: readonly SheetCiteOut[];
  openCite: BlockContext["openCite"];
  /** Show only the first and last page of a longer list. */
  ends?: boolean;
}) {
  const seen = new Set<string>();
  const unique = cites.filter((c) => {
    const key = `${c.document_id}:${c.page}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  const first = unique[0];
  const last = unique.at(-1);
  const shown = ends && first && last && unique.length > 2 ? [first, last] : unique;
  return (
    <span className="cites">
      {shown.map((c, i) => (
        <span key={`${c.document_id}:${c.page}`}>
          {shown !== unique && i === 1 && "to "}
          <SourceCite
            documentId={c.document_id}
            page={c.page}
            label={citeLabel(c)}
            onOpen={openCite}
          />
        </span>
      ))}
    </span>
  );
}

function flowSteps(nodes: readonly FlowNode[]): {
  id: string;
  text: ReactNode;
  edge?: string;
  children?: ReturnType<typeof flowSteps>;
}[] {
  return nodes.map((node) => ({
    id: node.id,
    text: richText(node.text),
    ...(node.edge !== undefined ? { edge: node.edge } : {}),
    ...(node.children ? { children: flowSteps(node.children) } : {}),
  }));
}

function Callout({
  block,
  title,
  ctx,
  children,
}: {
  block: SheetBlockOut;
  title: string;
  ctx: BlockContext;
  children: ReactNode;
}) {
  return (
    <div className="sheet-block sheet-block-callout" id={`block-${block.id}`}>
      {children}
      <FlagButton block={block} title={title} ctx={ctx} />
    </div>
  );
}

function FlagButton({
  block,
  title,
  ctx,
}: {
  block: SheetBlockOut;
  title: string;
  ctx: BlockContext;
}) {
  return (
    <span className="sheet-flag">
      <Button
        variant="quiet"
        size="sm"
        aria-label={`Flag block: ${title}`}
        onClick={() => ctx.flag(block, title)}
      >
        Flag
      </Button>
    </span>
  );
}

/** The blocks that sit beside a section instead of in it. */
export function isNote(block: SheetBlockOut): boolean {
  return block.kind === "hook" || block.kind === "pitfall" || block.kind === "memory_aid";
}

/** A block's own title, for the kinds that have one. */
export function blockTitle(block: SheetBlockOut): string | null {
  const body = typedBody(block.kind, block.body);
  if ("label" in body) return body.label;
  if ("caption" in body) return body.caption;
  return body.kind === "example" ? body.title : null;
}

/** One drafted block, drawn by its kind. Text is plain with `**bold**`; MathML is sanitised. */
export function BlockView({ block, ctx }: { block: SheetBlockOut; ctx: BlockContext }) {
  const body: BlockBody = typedBody(block.kind, block.body);
  const cite =
    block.cites.length > 0 ? <Cites cites={block.cites} openCite={ctx.openCite} /> : null;
  const titled = (title: string, children: ReactNode) => (
    <SheetBlock
      title={title}
      cite={cite}
      wide
      tools={<FlagButton block={block} title={title} ctx={ctx} />}
    >
      {children}
    </SheetBlock>
  );
  switch (body.kind) {
    case "terms":
      return titled(
        body.label,
        <TermGrid
          label={body.label}
          recall={ctx.recall}
          terms={body.terms.map((t) => ({ term: t.term, definition: richText(t.definition) }))}
        />,
      );
    case "table":
      return titled(
        body.caption,
        <ComparisonTable
          caption={body.caption}
          rowHeader={body.row_header}
          columns={body.columns}
          rows={body.rows.map((r) => ({ label: r.label, cells: r.cells.map(richText) }))}
        />,
      );
    case "flow":
      return titled(
        body.label,
        <Flow label={body.label} layout={body.layout} steps={flowSteps(body.steps)} />,
      );
    case "formula": {
      const mathml = sanitizeMathml(body.mathml);
      return titled(
        body.label,
        <>
          {mathml ? (
            <Formula mathml={mathml} label={body.label} />
          ) : (
            <p className="formula formula-fallback">
              <code>{body.tex}</code>
            </p>
          )}
          {body.where.length > 0 && (
            <TermGrid
              label={`Where, in ${body.label}`}
              terms={body.where.map((w) => ({
                term: w.symbol,
                shown: texText(w.symbol),
                definition: richText(w.meaning),
              }))}
            />
          )}
        </>,
      );
    }
    case "example":
      return titled(
        body.title,
        <WorkedExample
          title={body.title}
          titleHidden
          given={richText(body.given)}
          {...(body.grid ? { grid: body.grid } : {})}
          steps={body.steps.map(richText)}
          answer={richText(body.answer)}
          recall={ctx.recall}
        />,
      );
    case "entries":
      return titled(
        body.caption,
        <Entries caption={body.caption} lines={body.lines} narration={body.narration ?? null} />,
      );
    case "key_idea":
      return (
        <Callout block={block} title="Key idea" ctx={ctx}>
          <KeyIdea cite={cite}>{richText(body.text)}</KeyIdea>
        </Callout>
      );
    case "pitfall": {
      const comments = [...idList(block.body.comment_ids)].filter((id) =>
        ctx.commentAnchors.has(id),
      );
      return (
        <Callout block={block} title="Common mistake" ctx={ctx}>
          <Pitfall cite={cite}>
            {richText(body.text)}
            {comments.map((id) => (
              <span key={id}>
                {" "}
                <TextLink to={`#comment-${id}`}>See what the examiner said.</TextLink>
              </span>
            ))}
          </Pitfall>
        </Callout>
      );
    }
    case "hook": {
      const asked = [...idList(block.body.exam_item_ids)].filter((id) => ctx.questions.has(id));
      return (
        <Callout block={block} title="In past exams" ctx={ctx}>
          <ExamHook cite={cite}>
            {richText(body.text)}
            {asked.map((id) => (
              <span key={id}>
                {" "}
                <TextLink to={itemHref(id)}>{ctx.questions.get(id)}</TextLink>
              </span>
            ))}
          </ExamHook>
        </Callout>
      );
    }
    case "memory_aid":
      return (
        <Callout block={block} title="Memory aid" ctx={ctx}>
          <MemoryAid
            form={body.form}
            encodes={
              ctx.blockTitles.has(body.encodes) && (
                <span className="text-secondary">For: {ctx.blockTitles.get(body.encodes)}.</span>
              )
            }
          >
            {richText(body.text)}
          </MemoryAid>
        </Callout>
      );
    case "printed":
      return (
        <Callout block={block} title="As printed" ctx={ctx}>
          <Printed
            printed={richText(body.printed)}
            standard={richText(body.standard)}
            cite={cite}
          />
        </Callout>
      );
  }
}

function idList(value: unknown): number[] {
  return Array.isArray(value) ? value.filter((v): v is number => typeof v === "number") : [];
}
