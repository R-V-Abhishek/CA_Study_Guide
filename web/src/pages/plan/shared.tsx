/** Pieces shared by Today and the Plan pages (both F2, lane C). */
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link } from "react-router";
import { api, unwrap, type Schemas } from "../../api/client";
import { keys } from "../../api/keys";
import { formatDay } from "../../lib/format";
import { conceptHref } from "../../lib/links";
import { Badge, ProblemMessage, Skeleton } from "../../ui";

export type PlanEntry = Schemas["PlanEntryOut"];
export type LearntMark = Schemas["StudyMark"];

/** A link inside running text: underlined, so it is not told apart by colour alone. */
export function TextLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link to={to} className="underline">
      {children}
    </Link>
  );
}

export const SETTINGS_PATH = "/settings";

/** `/api/calendar` for a range of at most 92 days (one request per view). */
export function useCalendar(from: string, to: string) {
  return useQuery({
    queryKey: keys.calendar(from, to),
    queryFn: () => unwrap(api.GET("/api/calendar", { params: { query: { from, to } } })),
  });
}

export function useStudySettings() {
  return useQuery({
    queryKey: keys.settings(),
    queryFn: () => unwrap(api.GET("/api/settings")),
  });
}

/** One planned entry: pass, concept, and what the plan says about it. */
export function EntryLine({ entry }: { entry: PlanEntry }) {
  return (
    <span>
      <Badge kind="pass" pass={entry.pass_no} />{" "}
      <TextLink to={conceptHref(entry.concept.id)}>{entry.concept.title}</TextLink>{" "}
      <span className="text-secondary">{entry.concept.path}</span>
      {entry.rolled_over && (
        <span className="text-margin"> rolled over from {formatDay(entry.planned_day)}</span>
      )}{" "}
      {entry.origin === "auto" ? (
        <Badge kind="auto" />
      ) : (
        <span className="text-secondary">manual</span>
      )}
      {entry.done && <span className="text-secondary"> done</span>}
    </span>
  );
}

/** One learnt mark: pass, concept and how it was logged. */
export function MarkLine({ mark }: { mark: LearntMark }) {
  return (
    <span>
      <Badge kind="pass" pass={mark.pass_no} />{" "}
      <TextLink to={conceptHref(mark.concept.id)}>{mark.concept.title}</TextLink>{" "}
      <span className="text-secondary">{mark.concept.path}</span>{" "}
      {mark.via === "auto" ? <Badge kind="auto" /> : null}
    </span>
  );
}

export const VIA_NOTE: Record<LearntMark["via"], string> = {
  direct: "marked",
  cascade: "cascade",
  auto: "auto",
};

/** A ledger row's content: the line on the left, its actions on the right. */
export function RowShell({ children, actions }: { children: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-rule pb-2 pt-1">
      <div className="min-w-0">{children}</div>
      {actions !== undefined && (
        <div className="flex flex-wrap items-baseline gap-2">{actions}</div>
      )}
    </div>
  );
}

/** A query's loading and error states; `children` runs once there is data. */
export function Loaded<T>({
  query,
  label,
  children,
}: {
  query: {
    isPending: boolean;
    isError: boolean;
    error: unknown;
    data: T | undefined;
    refetch: () => unknown;
  };
  label: string;
  children: (data: T) => ReactNode;
}) {
  if (query.isPending) return <Skeleton label={label} variant="rows" lines={2} />;
  if (query.isError || query.data === undefined)
    return <ProblemMessage error={query.error} onRetry={() => void query.refetch()} />;
  return <>{children(query.data)}</>;
}

export function pagesText(pages: number): string {
  return pages === 1 ? "1 page" : `${pages} pages`;
}
