import { useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { useFlagBlock, useSheet } from "../../api/sheets";
import type { SheetBlockOut, SheetOut } from "../../api/sheets";
import { displayTitle, formatDate, formatMonth, formatNumber } from "../../lib/format";
import { conceptHref, itemHref } from "../../lib/links";
import {
  Button,
  Dialog,
  EmptyState,
  ExamStrip,
  ExaminerSaid,
  Page,
  ProblemMessage,
  SheetSection,
  Skeleton,
  TextField,
  WeightBar,
  useToast,
} from "../../ui";
import { BlockView, Cites, type BlockContext } from "./BlockView";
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

function SheetView({ sheet }: { sheet: SheetOut }) {
  const [recall, setRecall] = useState(false);
  const [open, setOpen] = useState<OpenPage | null>(null);
  const [flagging, setFlagging] = useState<{ block: SheetBlockOut; title: string } | null>(null);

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

  const ctx: BlockContext = {
    recall,
    openCite: (documentId, page) => setOpen({ documentId, page }),
    flag: (block, title) => setFlagging({ block, title }),
    questions,
    commentAnchors: new Set(sheet.examiner_said.map((c) => c.comment_id)),
  };

  return (
    <Page
      title={displayTitle(sheet.title)}
      context={`Paper ${sheet.concept.paper} summary`}
      actions={<Link to={conceptHref(sheet.concept.id)}>Read the chapter</Link>}
    >
      <div className="sheet-layout" data-source={open ? "open" : "closed"}>
        <div className="sheet-main">
          <div className="sheet-head">
            <p className="drafted">Drafted summary, check against source</p>
            <p className="sheet-provenance text-secondary">
              {sheet.drafted_by ? `Drafted by ${sheet.drafted_by}` : "Drafted by an agent"}
              {sheet.verified_by ? `, checked by ${sheet.verified_by}` : ""}
              {sheet.published_at ? `, published ${formatDate(sheet.published_at)}` : ""}. Every
              block cites its pages; none of it is ICAI&apos;s own wording.
            </p>
            {sheet.stale && (
              <p className="sheet-stale" role="status">
                The cited pages have changed since this sheet was drafted. Check each block against
                the source.
              </p>
            )}
          </div>

          <div className="sheet-tools">
            <nav className="sheet-chips" aria-label="Sections">
              {sheet.sections.map((s) => (
                <a key={s.number} className="chip" href={`#section-${s.number}`}>
                  {s.number} {s.title}
                </a>
              ))}
            </nav>
            <div className="sheet-actions">
              <Button size="sm" aria-pressed={recall} onClick={() => setRecall((value) => !value)}>
                Recall mode
              </Button>
              <Button size="sm" onClick={() => window.print()}>
                Print
              </Button>
            </div>
          </div>

          <section className="sheet-summary" aria-label="Exam history">
            <h2 className="sheet-summary-title">Asked in the exam</h2>
            {strip(sheet.exam, "this unit")}
            {!sheet.resolved_to_unit && (
              <p className="text-secondary">
                These marks are counted for the whole chapter: they could not be told apart by unit.
              </p>
            )}
            {sheet.weightage && <Weightage weightage={sheet.weightage} />}
          </section>

          {sheet.examiner_said.length > 0 && (
            <section className="sheet-summary" aria-label="What the examiner said">
              <h2 className="sheet-summary-title">What the examiner said</h2>
              {sheet.examiner_said.map((c) => (
                <div key={c.comment_id} id={`comment-${c.comment_id}`}>
                  <ExaminerSaid
                    text={c.text}
                    source={`${c.label ?? "paper level"}, ${attemptLabel(c.attempt)}`}
                    {...(c.item_id !== null ? { href: itemHref(c.item_id) } : {})}
                  />
                </div>
              ))}
            </section>
          )}

          <div key={recall ? "recall" : "read"}>
            {sheet.sections.map((section) => (
              <SheetSection
                key={section.number}
                number={section.number}
                title={section.title}
                subtitle={section.subtitle}
                anchor={`section-${section.number}`}
                drafted={false}
                citation={
                  section.cites.length > 0 ? (
                    <>
                      Summarises <Cites cites={section.cites} openCite={ctx.openCite} />
                    </>
                  ) : (
                    "Summarises this unit"
                  )
                }
                lead={section.exam ? strip(section.exam, `section ${section.number}`) : undefined}
              >
                {section.blocks.map((block) => (
                  <BlockView key={block.id} block={block} ctx={ctx} />
                ))}
              </SheetSection>
            ))}
          </div>

          {sheet.omitted.length > 0 && (
            <section className="sheet-summary" aria-label="Left out of this sheet">
              <h2 className="sheet-summary-title">Left out of this sheet</h2>
              <ul>
                {sheet.omitted.map((o, i) => (
                  <li key={i}>
                    {o.topic ? `${displayTitle(o.topic.title)}: ` : ""}
                    {o.reason}
                  </li>
                ))}
              </ul>
            </section>
          )}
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
