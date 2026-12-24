import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useParams } from "react-router";
import { useFlagBlock, useSheet } from "../../api/sheets";
import type { SheetBlockOut, SheetOut } from "../../api/sheets";
import { displayTitle, formatDate, formatMonth, formatNumber } from "../../lib/format";
import { chapterHref, itemHref, reviseHref, sheetHref } from "../../lib/links";
import {
  Button,
  Columns,
  Dialog,
  EmptyState,
  ExamStrip,
  ExaminerSaid,
  Page,
  Panel,
  ProblemMessage,
  SheetSection,
  Skeleton,
  TextField,
  WeightBar,
  useToast,
} from "../../ui";
import { BlockView, blockTitle, Cites, isNote, type BlockContext } from "./BlockView";
import { SourcePanel, type OpenPage } from "./SourcePanel";

type Exam = SheetOut["exam"];

function attemptLabel(attempt: string): string {
  try {
    return formatMonth(attempt);
  } catch {
    return attempt;
  }
}

function strip(exam: Exam, scope: string) {
  return (
    <ExamStrip
      attempts={exam.attempts}
      ofAttempts={exam.of_attempts}
      marks={formatNumber(exam.marks)}
      scope={scope}
      questions={exam.questions.map((q) => ({
        key: `${q.item_id}-${q.attempt}`,
        label: q.label,
        attempt: attemptLabel(q.attempt),
        marks: formatNumber(q.marks),
        href: itemHref(q.item_id),
      }))}
    />
  );
}

/** The declared range beside the observed share, on a bar whose scale is stated. */
function Weightage({ weightage }: { weightage: NonNullable<SheetOut["weightage"]> }) {
  const low = weightage.low === null ? null : Number(weightage.low);
  const high = weightage.high === null ? null : Number(weightage.high);
  const observed = weightage.observed_share === null ? null : Number(weightage.observed_share);
  const top = Math.max(high ?? 0, observed ?? 0);
  const scaleMax = Math.max(5, Math.ceil(top / 5) * 5);
  const declared =
    low !== null && high !== null
      ? `ICAI declares ${formatNumber(low)} to ${formatNumber(high)}% of the paper${
          weightage.section ? ` for section ${weightage.section}` : ""
        }.`
      : "ICAI declares no range for this section.";
  return (
    <div className="sheet-weight">
      <p>{declared}</p>
      {observed !== null ? (
        <WeightBar
          label="Observed"
          share={observed}
          scaleMax={scaleMax}
          {...(low !== null && high !== null ? { range: { low, high } } : {})}
          note={`Share of attributed marks over ${weightage.n} attempts. The bar's full width is ${scaleMax}% of the paper${
            low !== null ? "; the shaded band is the declared range" : ""
          }.`}
        />
      ) : (
        <p className="text-secondary">No observed share yet.</p>
      )}
    </div>
  );
}

function FlagDialog({
  target,
  onClose,
}: {
  target: { block: SheetBlockOut; title: string } | null;
  onClose: () => void;
}) {
  const toast = useToast();
  const [reason, setReason] = useState("");
  const flag = useFlagBlock();
  const close = () => {
    setReason("");
    flag.reset();
    onClose();
  };
  const submit = () => {
    if (!target || !reason.trim()) return;
    flag.mutate(
      { blockId: target.block.id, reason: reason.trim() },
      {
        onSuccess: () => {
          toast.show({ message: "Flag raised" });
          close();
        },
      },
    );
  };
  return (
    <Dialog
      open={target !== null}
      title={target ? `Flag: ${target.title}` : "Flag a block"}
      description="Say what is wrong. A later pass redrafts the block; nothing changes in the app."
      onClose={close}
      actions={
        <>
          <Button onClick={close}>Cancel</Button>
          <Button
            variant="primary"
            busy={flag.isPending}
            disabled={!reason.trim()}
            onClick={submit}
          >
            Raise flag
          </Button>
        </>
      }
    >
      <form
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <TextField
          label="What is wrong with this block?"
          name="reason"
          value={reason}
          onChange={setReason}
        />
        {flag.error && <ProblemMessage error={flag.error} />}
      </form>
    </Dialog>
  );
}

/** Which part of the sheet the address names: `#section-3`, `#exams` or one examiner's comment. */
function partOf(hash: string, sheet: SheetOut): string {
  if (hash === "#exams" || hash.startsWith("#comment-")) return "exams";
  const number = hash.replace("#section-", "");
  return (
    sheet.sections.find((s) => s.number === number)?.number ?? sheet.sections[0]?.number ?? "exams"
  );
}

/** The past-exam record, the examiner's words, and what the sheet is. */
function PastExams({ sheet }: { sheet: SheetOut }) {
  return (
    <Columns
      start={
        <>
          <Panel title="In past exams">
            {strip(sheet.exam, "this unit")}
            {!sheet.resolved_to_unit && (
              <p className="text-secondary">
                These marks are counted for the whole chapter: they could not be told apart by unit.
              </p>
            )}
            {sheet.weightage && <Weightage weightage={sheet.weightage} />}
          </Panel>
          <Panel title="About this summary">
            <p className="text-secondary">
              {sheet.verified_by
                ? "Drafted by an AI agent and checked against its source pages by another"
                : "Drafted by an AI agent"}
              {sheet.published_at ? `, published ${formatDate(sheet.published_at)}` : ""}. Every
              block cites its pages; none of it is ICAI&apos;s own wording.
            </p>
            {sheet.omitted.length > 0 && (
              <>
                <h3>Left out</h3>
                <ul className="sheet-omitted">
                  {sheet.omitted.map((o, i) => (
                    <li key={i}>
                      {o.topic ? `${displayTitle(o.topic.title)}: ` : ""}
                      {o.reason}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </Panel>
        </>
      }
      end={
        <Panel title="What the examiner said">
          {sheet.examiner_said.length === 0 && (
            <EmptyState title="No examiner's comments on this unit" />
          )}
          {sheet.examiner_said.map((c) => (
            <div key={c.comment_id} id={`comment-${c.comment_id}`} className="sheet-comment">
              <ExaminerSaid
                text={c.text}
                source={`${c.label ?? "paper level"}, ${attemptLabel(c.attempt)}`}
                {...(c.item_id !== null ? { href: itemHref(c.item_id) } : {})}
              />
            </div>
          ))}
        </Panel>
      }
    />
  );
}

function SheetView({ sheet }: { sheet: SheetOut }) {
  const { hash } = useLocation();
  const [recall, setRecall] = useState(false);
  const [open, setOpen] = useState<OpenPage | null>(null);
  const [flagging, setFlagging] = useState<{ block: SheetBlockOut; title: string } | null>(null);
  const part = partOf(hash, sheet);

  // A new part starts at its top; a link to one comment goes to that comment.
  const shown = useRef(hash);
  useEffect(() => {
    if (shown.current === hash) return;
    shown.current = hash;
    const comment = hash.startsWith("#comment-") ? document.getElementById(hash.slice(1)) : null;
    if (comment) comment.scrollIntoView();
    else window.scrollTo(0, 0);
  }, [hash]);

  const folios = useMemo(() => {
    const map = new Map<string, string>();
    for (const section of sheet.sections) {
      for (const cite of [...section.cites, ...section.blocks.flatMap((b) => b.cites)]) {
        if (cite.folio) map.set(`${cite.document_id}:${cite.page}`, cite.folio);
      }
    }
    return map;
  }, [sheet.sections]);

  const questions = useMemo(() => {
    const map = new Map<number, string>();
    for (const q of [
      ...sheet.exam.questions,
      ...sheet.sections.flatMap((s) => s.exam?.questions ?? []),
    ]) {
      map.set(q.item_id, `${q.label}, ${attemptLabel(q.attempt)}`);
    }
    return map;
  }, [sheet]);

  const blockTitles = useMemo(() => {
    const map = new Map<string, string>();
    for (const section of sheet.sections)
      section.blocks.forEach((block, i) => {
        const title = blockTitle(block);
        if (title) map.set(`${section.number}.${i + 1}`, title);
      });
    return map;
  }, [sheet.sections]);

  const ctx: BlockContext = {
    recall,
    openCite: (documentId, page) => setOpen({ documentId, page }),
    flag: (block, title) => setFlagging({ block, title }),
    questions,
    commentAnchors: new Set(sheet.examiner_said.map((c) => c.comment_id)),
    blockTitles,
  };
  const chapter = sheet.concept.id;

  return (
    <Page
      title={displayTitle(sheet.title)}
      context={
        <>
          <Link to={reviseHref(sheet.concept.paper)}>Paper {sheet.concept.paper} summaries</Link>
          <span className="sheet-drafted">Drafted summary, check against source</span>
        </>
      }
      actions={
        <nav className="view-links" aria-label="Chapter views">
          <Link to={chapterHref(chapter)}>Read</Link>
          <Link to={sheetHref(sheet.id)} aria-current="page">
            Summary
          </Link>
          <Link to={chapterHref(chapter, { view: "questions" })}>Questions</Link>
          <Link to={chapterHref(chapter, { view: "notes" })}>Notes</Link>
        </nav>
      }
    >
      {sheet.stale && (
        <p className="sheet-stale" role="status">
          The cited pages have changed since this sheet was drafted. Check each block against the
          source.
        </p>
      )}
      <div className="sheet-layout" data-source={open ? "open" : "closed"}>
        <div className="sheet-side">
          <nav aria-label="Sections">
            <ol className="sheet-nav">
              {sheet.sections.map((s) => (
                <li key={s.number}>
                  <Link
                    to={`#section-${s.number}`}
                    replace
                    aria-current={part === s.number ? "true" : undefined}
                  >
                    <span className="sheet-nav-number">{s.number}</span> <span>{s.title}</span>
                  </Link>
                </li>
              ))}
              <li>
                <Link to="#exams" replace aria-current={part === "exams" ? "true" : undefined}>
                  <span className="sheet-nav-number" /> <span>Past exams</span>
                </Link>
              </li>
            </ol>
          </nav>
          <div className="sheet-actions">
            <Button size="sm" aria-pressed={recall} onClick={() => setRecall((value) => !value)}>
              Test yourself
            </Button>
            <Button size="sm" variant="quiet" onClick={() => window.print()}>
              Print
            </Button>
          </div>
        </div>
        {/* Every part stays in the page, so printing gives the whole sheet. */}
        <div className="sheet-main" key={recall ? "recall" : "read"}>
          {sheet.sections.map((section, i) => {
            const next = sheet.sections[i + 1];
            const notes = section.blocks.filter(isNote);
            const lead = section.exam ? strip(section.exam, `section ${section.number}`) : null;
            return (
              <div key={section.number} className="sheet-part" hidden={part !== section.number}>
                <SheetSection
                  number={section.number}
                  title={section.title}
                  subtitle={section.subtitle}
                  drafted={false}
                  citation={
                    section.cites.length > 0 && (
                      <>
                        Summarises <Cites cites={section.cites} openCite={ctx.openCite} ends />
                      </>
                    )
                  }
                  {...(notes.length > 0 || lead
                    ? {
                        notes: (
                          <>
                            {lead}
                            {notes.map((block) => (
                              <BlockView key={block.id} block={block} ctx={ctx} />
                            ))}
                          </>
                        ),
                      }
                    : {})}
                >
                  {section.blocks
                    .filter((block) => !isNote(block))
                    .map((block) => (
                      <BlockView key={block.id} block={block} ctx={ctx} />
                    ))}
                </SheetSection>
                <p className="sheet-next">
                  <Link
                    className="btn btn-secondary btn-md"
                    to={next ? `#section-${next.number}` : "#exams"}
                    replace
                  >
                    Next: {next ? next.title : "Past exams"}
                  </Link>
                </p>
              </div>
            );
          })}
          <div className="sheet-part" hidden={part !== "exams"}>
            <PastExams sheet={sheet} />
          </div>
        </div>
        {open && (
          <SourcePanel
            open={open}
            folios={folios}
            onMove={(page) => setOpen({ ...open, page })}
            onClose={() => setOpen(null)}
          />
        )}
      </div>
      <FlagDialog target={flagging} onClose={() => setFlagging(null)} />
    </Page>
  );
}

/** `/revise/:sheetId`: one drafted revision sheet, with its source pages beside it. */
export function SheetPage() {
  const id = Number(useParams().sheetId);
  const valid = Number.isInteger(id) && id > 0;
  const sheet = useSheet(id, valid);
  if (!valid)
    return (
      <Page title="Summaries">
        <EmptyState title="Not a sheet address" />
      </Page>
    );
  if (sheet.isPending)
    return (
      <Page title="Summaries">
        <Skeleton label="Loading sheet" variant="rows" />
      </Page>
    );
  if (sheet.isError)
    return (
      <Page title="Summaries">
        <ProblemMessage error={sheet.error} onRetry={() => void sheet.refetch()} />
      </Page>
    );
  return <SheetView sheet={sheet.data} />;
}
