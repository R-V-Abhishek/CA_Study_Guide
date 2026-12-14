import { useQuery } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { api, unwrap } from "../../api/client";
import { keys } from "../../api/keys";
import { displayTitle, formatDay, formatNumber } from "../../lib/format";
import { conceptHref, sheetHref } from "../../lib/links";
import { Badge, Icon, MarginRow, TextLink } from "../../ui";
import type { PlanEntry } from "../plan/shared";
import { earliestPlannedDay, groupEntries, type ChapterGroup, type PaperGroup } from "./grouping";

function topicCount(n: number): string {
  return `${formatNumber(n)} ${n === 1 ? "topic" : "topics"}`;
}

function pageCount(n: number): string {
  return `${formatNumber(n)} ${n === 1 ? "page" : "pages"}`;
}

function Toggle({ name, open, onToggle }: { name: string; open: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      className="tree-toggle"
      aria-expanded={open}
      aria-label={`${open ? "Collapse" : "Expand"} ${name}`}
      onClick={onToggle}
    >
      <Icon name={open ? "collapse" : "expand"} />
    </button>
  );
}

/** A margin row whose margin figure sits on the first line's baseline. */
function Row({ note, children }: { note: ReactNode; children: ReactNode }) {
  return (
    <div className="margin-row today-row">
      <div className="margin-cell">{note}</div>
      <div className="margin-content">{children}</div>
    </div>
  );
}

function EntryRow({ entry, actions }: { entry: PlanEntry; actions: ReactNode }) {
  return (
    <Row note={<>{formatNumber(entry.pages)}&nbsp;p</>}>
      <div className="today-entry">
        <div className="today-entry-main">
          <Badge kind="pass" pass={entry.pass_no} />{" "}
          <span className="today-entry-title">
            <TextLink to={conceptHref(entry.concept.id)}>
              {displayTitle(entry.concept.title)}
            </TextLink>
          </span>{" "}
          <span className="text-secondary">{entry.concept.path}</span>
          {entry.sheet_id != null && (
            <>
              {" "}
              <TextLink quiet to={sheetHref(entry.sheet_id)}>
                Revision sheet
              </TextLink>
            </>
          )}
          {entry.rolled_over && <span className="text-margin today-marker"> rolled over</span>}
          {entry.origin === "manual" && <span className="text-secondary"> manual</span>}
          {entry.done && <span className="text-secondary"> done</span>}
        </div>
        <div className="today-entry-actions">{actions}</div>
      </div>
    </Row>
  );
}

function ChapterSection({
  group,
  alone,
  open,
  onToggle,
  actions,
}: {
  group: ChapterGroup;
  /** The only chapter planned for its paper today: the paper heading already names it. */
  alone: boolean;
  open: boolean;
  onToggle: () => void;
  actions: (entry: PlanEntry) => ReactNode;
}) {
  // Every chapter gets a subheading, so a one-topic chapter never reads as part of the chapter
  // above it. Only a paper's lone one-topic chapter goes without, under the paper heading.
  const heading = group.chapter !== null && !(alone && group.entries.length === 1);
  const rolled = group.rolledOver.length;
  const title = group.chapter ? displayTitle(group.chapter.title) : "";
  return (
    <>
      {heading && (
        <MarginRow>
          <div className="today-subhead">
            <Toggle name={title} open={open} onToggle={onToggle} />
            <h4>{title}</h4>
            <span className="text-secondary">
              {topicCount(group.entries.length)}, {pageCount(group.pages)}
            </span>
            {rolled > 0 && (
              <p className="today-rolled text-secondary">
                {formatNumber(rolled)} rolled over from{" "}
                {formatDay(earliestPlannedDay(group.rolledOver), { year: false })}
              </p>
            )}
          </div>
        </MarginRow>
      )}
      {(open || !heading) &&
        group.entries.map((entry) => (
          <EntryRow
            key={entry.id ?? `${entry.concept.id}-${entry.pass_no}`}
            entry={entry}
            actions={actions(entry)}
          />
        ))}
    </>
  );
}

function PaperSection({
  group,
  name,
  collapsed,
  toggle,
  actions,
}: {
  group: PaperGroup;
  name: string;
  collapsed: ReadonlySet<string>;
  toggle: (key: string) => void;
  actions: (entry: PlanEntry) => ReactNode;
}) {
  const key = `paper:${group.paper}`;
  const open = !collapsed.has(key);
  return (
    <>
      <Row note={<b>{formatNumber(group.pages)}&nbsp;p</b>}>
        <div className="today-head">
          <Toggle name={name} open={open} onToggle={() => toggle(key)} />
          <h3>{name}</h3>
          <span className="text-secondary">{topicCount(group.topics)}</span>
        </div>
      </Row>
      {open &&
        group.chapters.map((chapter) => (
          <ChapterSection
            key={chapter.key}
            group={chapter}
            alone={group.chapters.length === 1}
            open={!collapsed.has(chapter.key)}
            onToggle={() => toggle(chapter.key)}
            actions={actions}
          />
        ))}
    </>
  );
}

/** Today's planned entries by paper and chapter. Collapsing lasts for this page view only. */
export function PlannedList({
  entries,
  actions,
}: {
  entries: readonly PlanEntry[];
  actions: (entry: PlanEntry) => ReactNode;
}) {
  const papers = useQuery({
    queryKey: keys.papers(),
    queryFn: () => unwrap(api.GET("/api/papers")),
  });
  const [collapsed, setCollapsed] = useState<ReadonlySet<string>>(new Set());
  const toggle = (key: string) =>
    setCollapsed((current) => {
      const next = new Set(current);
      if (!next.delete(key)) next.add(key);
      return next;
    });
  return (
    <>
      {groupEntries(entries).map((group) => {
        const title = papers.data?.find((p) => p.paper === group.paper)?.title;
        return (
          <PaperSection
            key={group.paper}
            group={group}
            name={title ? `Paper ${group.paper}: ${title}` : `Paper ${group.paper}`}
            collapsed={collapsed}
            toggle={toggle}
            actions={actions}
          />
        );
      })}
    </>
  );
}
