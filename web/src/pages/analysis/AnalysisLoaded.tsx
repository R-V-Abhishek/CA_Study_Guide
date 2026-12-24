import type { ReactNode } from "react";
import { EmptyState, ProblemMessage, Skeleton } from "../../ui";
import { basisLine, HISTORY_NOTE, isNotBuilt, type AnalysisBase } from "./analysisLogic";

type QueryLike<T> = {
  isPending: boolean;
  isError: boolean;
  error: unknown;
  data: T | undefined;
  refetch: () => unknown;
};

/** What every analysis view says first: its n, the rule version and when it was built. */
export function BasisNote({ data }: { data: AnalysisBase }) {
  return (
    <p className="analysis-basis text-secondary">
      {basisLine(data)} {HISTORY_NOTE}
    </p>
  );
}

/**
 * A query's states for an analysis view: loading, 501 (not built), a failure, "never
 * analysed" (`generated_at: null`), and otherwise the view, under its basis line.
 */
export function AnalysisLoaded<T extends AnalysisBase>({
  query,
  label,
  isEmpty,
  emptyText,
  basisLast = false,
  basisHidden = false,
  children,
}: {
  query: QueryLike<T>;
  label: string;
  /** True when the loaded response holds nothing to show. */
  isEmpty?: (data: T) => boolean;
  emptyText?: string;
  /** Puts the basis line under the view instead of above it. */
  basisLast?: boolean;
  /** For a part of a view whose other part already shows its basis. */
  basisHidden?: boolean;
  children: (data: T) => ReactNode;
}) {
  if (query.isPending) return <Skeleton label={label} variant="rows" lines={3} />;
  if (query.isError || query.data === undefined) {
    if (isNotBuilt(query.error)) {
      return (
        <EmptyState title="This analysis is not built yet.">
          The server has not been given the analysis code. Nothing is wrong with your data.
        </EmptyState>
      );
    }
    return <ProblemMessage error={query.error} onRetry={() => void query.refetch()} />;
  }
  const data = query.data;
  if (data.generated_at === null) {
    return (
      <EmptyState title="Not analysed yet.">
        The exam papers have not been analysed. Run <code>caf2 analyse</code>, then reload.
      </EmptyState>
    );
  }
  if (isEmpty?.(data)) {
    return (
      <>
        <BasisNote data={data} />
        <EmptyState title={emptyText ?? "Nothing to show."} />
      </>
    );
  }
  return (
    <>
      {!basisLast && !basisHidden && <BasisNote data={data} />}
      {children(data)}
      {basisLast && !basisHidden && <BasisNote data={data} />}
    </>
  );
}
