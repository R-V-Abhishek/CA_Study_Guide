import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";
import { ApiProblem, api, invalidate, unwrap, type Schemas } from "../../api/client";
import { STALE_AFTER } from "../../api/keys";
import { formatDay, formatNumber } from "../../lib/format";
import {
  Button,
  ConfirmDialog,
  EmptyState,
  MarginRow,
  PASS_LABELS,
  Panel,
  ProblemMessage,
  Skeleton,
  StatList,
  TextLink,
  useToast,
} from "../../ui";
import { weekStart } from "./dates";
import { PlanFrame } from "./PlanFrame";
import { EntryLine, RowShell, SETTINGS_PATH, pagesText, useStudySettings } from "./shared";

type Draft = Schemas["PlanDraft"];

function NoExamDate() {
  return (
    <MarginRow>
      <EmptyState title="A plan needs an exam date.">
        The planner works back from the exam.{" "}
        <TextLink to={SETTINGS_PATH}>Set the exam date in Settings</TextLink>, then preview a draft
        here.
      </EmptyState>
    </MarginRow>
  );
}

function Capacity({
  draft,
  settings,
}: {
  draft: Draft;
  settings: Schemas["StudySettings-Output"];
}) {
  const fits = draft.overload.length === 0 && draft.unplaced.length === 0;
  return (
    <Panel title="Does it fit?">
      <MarginRow>
        <p role="status">
          <b>{fits ? "It fits." : "It does not fit."}</b>{" "}
          {fits
            ? "Every topic and pass has a day before the exam, and no week is over capacity."
            : "Some topics have no day, or some weeks are over capacity. The details are below."}
        </p>
      </MarginRow>
      {!fits && (
        <>
          {draft.unplaced.length > 0 && (
            <MarginRow
              note={
                <span className="text-margin">
                  <b>{formatNumber(draft.unplaced.length)}</b>unplaced
                </span>
              }
            >
              <p>
                <b>{formatNumber(draft.unplaced.length)} topics</b> have no day before the exam.
              </p>
              <ul className="m-0 list-none p-0">
                {draft.unplaced_by_pass.map((row) => (
                  <li key={row.pass_no}>
                    {PASS_LABELS[row.pass_no]}: {formatNumber(row.count)}
                  </li>
                ))}
              </ul>
            </MarginRow>
          )}
          {draft.overload.length > 0 && (
            <>
              {draft.overload.map((week) => (
                <MarginRow
                  key={week.week_start}
                  note={
                    <span className="text-margin">
                      <b>{formatDay(week.week_start, { year: false })}</b>over
                    </span>
                  }
                >
                  <RowShell>
                    Week of {formatDay(week.week_start)}: {pagesText(week.planned_pages)} planned,
                    room for {pagesText(week.capacity_pages)}
                  </RowShell>
                </MarginRow>
              ))}
            </>
          )}
          <MarginRow note={<b>What to change</b>}>
            <p>These Settings fields change how much fits:</p>
            <ul className="m-0 list-none p-0">
              <li>
                <TextLink to={SETTINGS_PATH}>Hours a week</TextLink>{" "}
                <span className="text-secondary">(now {settings.hours_per_week})</span>
              </li>
              <li>
                <TextLink to={SETTINGS_PATH}>Daily pages</TextLink>{" "}
                <span className="text-secondary">
                  (now {settings.daily_pages ?? "worked out from hours"})
                </span>
              </li>
              <li>
                <TextLink to={SETTINGS_PATH}>Papers</TextLink>{" "}
                <span className="text-secondary">
                  (now {settings.papers.map((p) => `P${p}`).join(", ")})
                </span>
              </li>
              <li>
                <TextLink to={SETTINGS_PATH}>Exam date</TextLink>{" "}
                <span className="text-secondary">
                  (now {settings.exam_date ? formatDay(settings.exam_date) : "not set"})
                </span>
              </li>
            </ul>
          </MarginRow>
        </>
      )}
    </Panel>
  );
}

function WeekEntries({ start, entries }: { start: string; entries: Draft["entries"] }) {
  const [open, setOpen] = useState(false);
  const pages = entries.reduce((sum, entry) => sum + entry.pages, 0);
  return (
    <MarginRow note={<b>{formatDay(start, { year: false })}</b>}>
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-rule pb-2 pt-1">
        <span>
          Week of {formatDay(start)}: {entries.length} {entries.length === 1 ? "entry" : "entries"},{" "}
          {pagesText(pages)}
        </span>
        <Button size="sm" variant="quiet" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? "Hide entries" : "Show entries"}
        </Button>
      </div>
      {open && (
        <ul className="m-0 list-none p-0">
          {entries.map((entry, i) => (
            <li key={i} className="py-1">
              <span className="text-secondary">{formatDay(entry.day, { year: false })} </span>
              <EntryLine entry={entry} />
            </li>
          ))}
        </ul>
      )}
    </MarginRow>
  );
}

function DraftResult({
  draft,
  settings,
  onApply,
}: {
  draft: Draft;
  settings: Schemas["StudySettings-Output"];
  onApply: () => void;
}) {
  const weeks = new Map<string, Draft["entries"]>();
  for (const entry of draft.entries) {
    const key = weekStart(entry.day);
    weeks.set(key, [...(weeks.get(key) ?? []), entry]);
  }
  return (
    <>
      <Capacity draft={draft} settings={settings} />
      <Panel
        title="Summary"
        aside={
          <Button variant="primary" onClick={onApply} disabled={draft.entries.length === 0}>
            Apply draft
          </Button>
        }
      >
        <MarginRow>
          <StatList
            label="Draft summary"
            items={[
              { value: formatNumber(draft.study_days), label: "study days before the exam" },
              { value: formatNumber(draft.pages_per_day), label: "pages a day of capacity" },
              { value: formatNumber(draft.entries.length), label: "entries" },
              { value: formatNumber(draft.pages), label: "pages" },
            ]}
          />
        </MarginRow>
      </Panel>
      <Panel title="Entries by week">
        {weeks.size === 0 ? (
          <MarginRow>
            <EmptyState title="Nothing to place.">
              Every selected topic already has a day or has been studied.
            </EmptyState>
          </MarginRow>
        ) : (
          [...weeks].map(([start, entries]) => (
            <WeekEntries key={start} start={start} entries={entries} />
          ))
        )}
      </Panel>
    </>
  );
}

export default function DraftView() {
  const navigate = useNavigate();
  const toast = useToast();
  const settings = useStudySettings();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [applyError, setApplyError] = useState<unknown>(null);

  const preview = useMutation({
    mutationFn: () => unwrap(api.POST("/api/plan/draft", { body: { apply: false } })),
    onSuccess: setDraft,
  });
  const apply = useMutation({
    mutationFn: () => unwrap(api.POST("/api/plan/draft", { body: { apply: true } })),
    onSuccess: (applied) => {
      setConfirming(false);
      setDraft(null);
      setApplyError(null);
      toast.show({
        message: `Draft applied: ${formatNumber(applied.entries.length)} entries`,
        action: { label: "Open calendar", onClick: () => void navigate("/plan/calendar") },
      });
      void invalidate(STALE_AFTER.study);
    },
    onError: setApplyError,
  });

  const noExam =
    (settings.data !== undefined && settings.data.exam_date === null) ||
    (preview.error instanceof ApiProblem && preview.error.code === "exam_date_required");

  return (
    <PlanFrame context="Preview a draft before it changes anything. The overload report comes first.">
      <Panel
        title="Draft the plan"
        aside={
          !noExam && (
            <Button
              variant={draft ? "secondary" : "primary"}
              busy={preview.isPending}
              disabled={settings.isPending}
              onClick={() => preview.mutate()}
            >
              Preview draft
            </Button>
          )
        }
      >
        {settings.isPending ? (
          <Skeleton label="Loading settings" />
        ) : settings.isError ? (
          <MarginRow>
            <ProblemMessage error={settings.error} onRetry={() => void settings.refetch()} />
          </MarginRow>
        ) : noExam ? (
          <NoExamDate />
        ) : (
          <MarginRow>
            <p>
              A draft places every unstudied topic and revision from today to the exam. Entries you
              moved by hand are kept.
            </p>
            {preview.isError && <ProblemMessage error={preview.error} />}
          </MarginRow>
        )}
      </Panel>
      {draft && settings.data && (
        <DraftResult draft={draft} settings={settings.data} onApply={() => setConfirming(true)} />
      )}
      <ConfirmDialog
        open={confirming}
        title="Apply this draft?"
        confirmLabel="Apply draft"
        busy={apply.isPending}
        error={applyError ?? undefined}
        onCancel={() => {
          setConfirming(false);
          setApplyError(null);
        }}
        onConfirm={() => apply.mutate()}
      >
        <p>
          This replaces your future auto entries with the draft. Entries you moved by hand (manual)
          and anything already studied stay as they are.
        </p>
      </ConfirmDialog>
    </PlanFrame>
  );
}
