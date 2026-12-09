import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router";
import { api, invalidate, meQuery, unwrap, type Schemas } from "../../api/client";
import { keys, STALE_AFTER } from "../../api/keys";
import { ConceptTree } from "../../features";
import { formatDay, formatNumber } from "../../lib/format";
import { dayHref } from "../../lib/links";
import {
  Button,
  ConfirmDialog,
  MarginRow,
  PASS_LABELS,
  Panel,
  ProblemMessage,
  SelectField,
  Skeleton,
  TextField,
  useToast,
  type PassNo,
} from "../../ui";
import { PlanFrame } from "./PlanFrame";
import { Loaded, TextLink, useStudySettings } from "./shared";

type ConceptNode = Schemas["ConceptNode"];
type MarkResult = Schemas["MarkResult"];
type UnmarkResult = Schemas["UnmarkResult"];
type Ref = Schemas["ConceptRef"];

type Pending =
  | { kind: "mark"; node: ConceptNode; pass: PassNo; day: string; preview: MarkResult }
  | { kind: "unmark"; node: ConceptNode; pass: PassNo; preview: UnmarkResult };

const PASS_OPTIONS = ([1, 2, 3, 4] as const).map((pass) => ({
  value: String(pass),
  label: PASS_LABELS[pass],
}));
const LISTED = 10;

function titles(refs: readonly Ref[]): string {
  const shown = refs.slice(0, LISTED).map((ref) => ref.title);
  const rest = refs.length - shown.length;
  return rest > 0 ? `${shown.join(", ")} and ${rest} more` : shown.join(", ");
}

function topicCount(n: number): string {
  return `${formatNumber(n)} ${n === 1 ? "topic" : "topics"}`;
}

function Preview({ pending }: { pending: Pending }) {
  if (pending.kind === "mark") {
    const { preview, node, pass, day } = pending;
    return (
      <>
        <p>
          {PASS_LABELS[pass]} on {formatDay(day)} for <b>{node.title}</b>
          {preview.cascaded.length > 0
            ? `, and these ${topicCount(preview.cascaded.length)} under it:`
            : "."}
        </p>
        {preview.cascaded.length > 0 && <p>{titles(preview.cascaded)}</p>}
        {preview.auto_completed.length > 0 && (
          <p>
            This also completes {titles(preview.auto_completed)}, because everything under{" "}
            {preview.auto_completed.length === 1 ? "it is" : "them is"} done.
          </p>
        )}
      </>
    );
  }
  const { preview, node, pass } = pending;
  return (
    <>
      <p>
        Removes {PASS_LABELS[pass]} from <b>{node.title}</b> and every topic under it that has it:{" "}
        {topicCount(preview.removed)} in all.
      </p>
      {preview.reopened.length > 0 && (
        <p>{titles(preview.reopened)} will no longer count as complete.</p>
      )}
    </>
  );
}

function Controls({
  pass,
  setPass,
  day,
  setDay,
  today,
}: {
  pass: PassNo;
  setPass: (pass: PassNo) => void;
  day: string;
  setDay: (day: string) => void;
  today: string;
}) {
  return (
    <MarginRow note={<b>Log a pass</b>}>
      <div className="flex flex-wrap items-end gap-4 py-2">
        <SelectField
          label="Pass"
          name="pass"
          value={String(pass)}
          options={PASS_OPTIONS}
          onChange={(value) => setPass(Number(value) as PassNo)}
        />
        <TextField
          label="Day studied"
          name="day"
          type="date"
          max={today}
          value={day}
          hint="Today unless you are logging an earlier day."
          onChange={setDay}
        />
      </div>
    </MarginRow>
  );
}

function PaperTrees({
  papers,
  pass,
  day,
  expanded,
  onProblem,
}: {
  papers: Schemas["Paper"][];
  pass: PassNo;
  day: string;
  expanded: readonly number[];
  onProblem: (problem: unknown) => void;
}) {
  const toast = useToast();
  const [pending, setPending] = useState<Pending | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  const [busyNode, setBusyNode] = useState<number | null>(null);
  const progress = useQuery({
    queryKey: keys.progress(),
    queryFn: () => unwrap(api.GET("/api/progress")),
  });

  const done = (message: string) => {
    setPending(null);
    setFailure(null);
    toast.show({ message });
    void invalidate(STALE_AFTER.study);
  };

  const preview = useMutation({
    mutationFn: async ({ kind, node }: { kind: "mark" | "unmark"; node: ConceptNode }) => {
      if (kind === "mark") {
        const result = await unwrap(
          api.POST("/api/study/marks", {
            body: { concept_id: node.id, pass_no: pass, day, apply: false },
          }),
        );
        return { kind, node, result } as const;
      }
      const result = await unwrap(
        api.DELETE("/api/study/marks", {
          params: { query: { concept_id: node.id, pass_no: pass } },
        }),
      );
      return { kind, node, result } as const;
    },
    onMutate: ({ node }) => setBusyNode(node.id),
    onSettled: () => setBusyNode(null),
    onSuccess: (outcome) => {
      onProblem(null);
      if (outcome.kind === "mark") {
        const { result, node } = outcome;
        if (result.already_done) {
          toast.show({ message: `${node.title} is already marked for ${PASS_LABELS[pass]}` });
        } else if (result.cascaded.length === 0 && result.auto_completed.length === 0) {
          apply.mutate({ kind: "mark", node, pass, day, preview: result });
        } else {
          setPending({ kind: "mark", node, pass, day, preview: result });
        }
      } else {
        setPending({ kind: "unmark", node: outcome.node, pass, preview: outcome.result });
      }
    },
    onError: onProblem,
  });

  const apply = useMutation({
    mutationFn: async (target: Pending): Promise<void> => {
      if (target.kind === "mark") {
        await unwrap(
          api.POST("/api/study/marks", {
            body: { concept_id: target.node.id, pass_no: target.pass, day, apply: true },
          }),
        );
      } else {
        await unwrap(
          api.DELETE("/api/study/marks", {
            params: {
              query: {
                concept_id: target.node.id,
                pass_no: target.pass,
                confirm: target.preview.confirm,
              },
            },
          }),
        );
      }
    },
    onSuccess: (_result, target) => {
      if (target.kind === "mark") {
        const count = 1 + target.preview.cascaded.length;
        done(`Marked ${topicCount(count)} as studied`);
      } else {
        done(`Unmarked ${topicCount(target.preview.removed)}`);
      }
    },
    onError: (error) => {
      if (pending === null) onProblem(error);
      else setFailure(error);
    },
  });

  const rowActions = (node: ConceptNode) => {
    const counts = node.progress.find((p) => p.pass_no === pass);
    const complete = counts !== undefined && counts.total > 0 && counts.done >= counts.total;
    const started = counts !== undefined && counts.done > 0;
    const busy = busyNode === node.id;
    return (
      <span className="ml-3 inline-flex gap-2 align-baseline">
        {!complete && (
          <Button
            size="sm"
            variant="quiet"
            busy={busy}
            aria-label={`Mark as studied: ${node.title}`}
            onClick={() => preview.mutate({ kind: "mark", node })}
          >
            Mark as studied
          </Button>
        )}
        {started && (
          <Button
            size="sm"
            variant="quiet"
            busy={busy}
            aria-label={`Unmark: ${node.title}`}
            onClick={() => preview.mutate({ kind: "unmark", node })}
          >
            Unmark
          </Button>
        )}
      </span>
    );
  };

  const count = pending
    ? pending.kind === "mark"
      ? 1 + pending.preview.cascaded.length
      : pending.preview.removed
    : 0;
  return (
    <>
      {papers.map((paper) => {
        const line = progress.data?.papers.find((p) => p.paper === paper.paper);
        return (
          <Panel
            key={paper.paper}
            title={`Paper ${paper.paper}: ${paper.title}`}
            aside={
              line && (
                <span className="text-secondary">
                  {formatNumber(line.pages_done)} of {formatNumber(line.pages_total)} pages read
                </span>
              )
            }
          >
            <ConceptTree
              paper={paper.paper}
              label={`Paper ${paper.paper} topics`}
              pass={pass}
              initiallyExpanded={expanded}
              titleHref={() => null}
              rowActions={rowActions}
            />
          </Panel>
        );
      })}
      {progress.data && progress.data.vanished.length > 0 && (
        <Panel title="Progress on topics that no longer exist">
          {progress.data.vanished.map((row) => (
            <MarginRow key={row.concept_id} note={`${row.rows} marks`}>
              <p>
                {row.title} <span className="text-secondary">{row.path}</span>
              </p>
            </MarginRow>
          ))}
        </Panel>
      )}
      <ConfirmDialog
        open={pending !== null}
        title={
          pending?.kind === "unmark"
            ? `Unmark ${topicCount(count)}?`
            : `Mark ${topicCount(count)} as studied?`
        }
        confirmLabel={
          pending?.kind === "unmark" ? `Unmark ${topicCount(count)}` : `Mark ${topicCount(count)}`
        }
        busy={apply.isPending}
        error={failure ?? undefined}
        onCancel={() => {
          setPending(null);
          setFailure(null);
        }}
        onConfirm={() => pending && apply.mutate(pending)}
      >
        {pending && <Preview pending={pending} />}
      </ConfirmDialog>
    </>
  );
}

function Trees({ today }: { today: string }) {
  const [params] = useSearchParams();
  const conceptId = Number(params.get("concept")) || null;
  const [pass, setPass] = useState<PassNo>(1);
  const [dayChoice, setDayChoice] = useState<string | null>(null);
  const [problem, setProblem] = useState<unknown>(null);
  const day = dayChoice || today;
  const settings = useStudySettings();
  const papers = useQuery({
    queryKey: keys.papers(),
    queryFn: () => unwrap(api.GET("/api/papers")),
  });
  const concept = useQuery({
    queryKey: keys.concept(conceptId ?? 0),
    queryFn: () =>
      unwrap(
        api.GET("/api/concepts/{concept_id}", { params: { path: { concept_id: conceptId! } } }),
      ),
    enabled: conceptId !== null,
  });
  const ready =
    !papers.isPending && !settings.isPending && (conceptId === null || !concept.isPending);
  const failed = papers.error ?? settings.error ?? (conceptId !== null ? concept.error : null);
  return (
    <>
      <Panel title="Topics" margin={formatDay(today)}>
        <Controls pass={pass} setPass={setPass} day={day} setDay={setDayChoice} today={today} />
        {day !== today && (
          <MarginRow>
            <p className="text-secondary">
              Marks will be logged on <TextLink to={dayHref(day)}>{formatDay(day)}</TextLink>.
            </p>
          </MarginRow>
        )}
        {problem !== null && (
          <MarginRow>
            <ProblemMessage error={problem} />
          </MarginRow>
        )}
      </Panel>
      {failed ? (
        <ProblemMessage error={failed} />
      ) : !ready ? (
        <Skeleton label="Loading topics" variant="rows" />
      ) : (
        <PaperTrees
          papers={(papers.data ?? []).filter(
            (paper) =>
              settings.data?.papers.includes(paper.paper) || concept.data?.paper === paper.paper,
          )}
          pass={pass}
          day={day}
          expanded={
            concept.data ? [...concept.data.ancestors.map((a) => a.id), concept.data.id] : []
          }
          onProblem={setProblem}
        />
      )}
    </>
  );
}

export default function TopicsView() {
  const me = useQuery(meQuery);
  return (
    <PlanFrame context="Mark topics as studied at any depth, or unmark them. Marking cascades to everything under a chapter.">
      <Loaded query={me} label="Loading topics">
        {(data) => <Trees today={data.today} />}
      </Loaded>
    </PlanFrame>
  );
}
