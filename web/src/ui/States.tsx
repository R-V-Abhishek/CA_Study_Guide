import type { ReactNode } from "react";
import { ApiProblem } from "../api/client";

export type EmptyStateProps = {
  title: string;
  /** One or two sentences: why it is empty and what fills it. */
  children?: ReactNode;
  action?: ReactNode;
};

export function EmptyState({ title, children, action }: EmptyStateProps) {
  return (
    <div className="empty-state">
      <p className="empty-state-title">{title}</p>
      {children !== undefined && <div>{children}</div>}
      {action}
    </div>
  );
}

export type ProblemMessageProps = {
  /** An ApiProblem, a network error or anything thrown. */
  error: unknown;
  title?: string;
  onRetry?: () => void;
};

function describe(error: unknown): { title: string; detail: string } {
  if (error instanceof ApiProblem) {
    if (error.status >= 500 || error.code === "unexpected_response") {
      return { title: "The server had a problem", detail: error.detail ?? error.title };
    }
    return { title: error.title, detail: error.detail ?? error.code };
  }
  if (error instanceof TypeError) {
    return { title: "No connection", detail: "The server could not be reached." };
  }
  return { title: "Something went wrong", detail: String(error) };
}

export function ProblemMessage({ error, title, onRetry }: ProblemMessageProps) {
  const text = describe(error);
  return (
    <div className="problem" role="alert">
      <p className="problem-title">{title ?? text.title}</p>
      <p>{text.detail}</p>
      {onRetry && (
        <button type="button" className="btn btn-secondary btn-sm" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export type SkeletonProps = {
  /** What is loading, for screen readers, e.g. "Loading settings". */
  label: string;
  variant?: "text" | "rows" | "block";
  lines?: number;
};

export function Skeleton({ label, variant = "text", lines = 3 }: SkeletonProps) {
  return (
    <div className={`skeleton skeleton-${variant}`} role="status" aria-label={label}>
      {Array.from({ length: variant === "block" ? 1 : lines }, (_, i) => (
        <span key={i} className="skeleton-line" aria-hidden="true" />
      ))}
    </div>
  );
}

export type KeyboardShortcutProps = {
  /** Keys pressed together, e.g. ["Ctrl", "K"] or ["?"]. */
  keys: readonly string[];
  /** What the shortcut does, shown after the keys. */
  children?: ReactNode;
};

export function KeyboardShortcut({ keys, children }: KeyboardShortcutProps) {
  return (
    <span className="shortcut">
      {keys.map((key, i) => (
        <span key={key}>
          {i > 0 && "+"}
          <kbd>{key}</kbd>
        </span>
      ))}
      {children !== undefined && <span className="shortcut-label"> {children}</span>}
    </span>
  );
}
