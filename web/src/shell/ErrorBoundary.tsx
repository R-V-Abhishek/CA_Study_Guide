import { Component, type ErrorInfo, type ReactNode } from "react";
import { useRouteError } from "react-router";
import { ProblemMessage } from "../ui";

type Props = { children: ReactNode; resetKey: string };
type State = { error: unknown };

/** Catches render and lazy-load failures below it; "Try again" renders the children again. */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: unknown): State {
    return { error: error ?? new Error("Unknown error") };
  }

  componentDidCatch(error: unknown, info: ErrorInfo): void {
    console.error(error, info.componentStack);
  }

  componentDidUpdate(previous: Props): void {
    if (previous.resetKey !== this.props.resetKey && this.state.error !== null) {
      this.setState({ error: null });
    }
  }

  render(): ReactNode {
    if (this.state.error === null) return this.props.children;
    return (
      <ProblemMessage
        error={this.state.error}
        title="This page failed to load"
        onRetry={() => this.setState({ error: null })}
      />
    );
  }
}

/** The router's `errorElement`: a failure outside the page boundary. */
export function RouteError() {
  const error = useRouteError();
  return (
    <main className="main" id="main">
      <ProblemMessage
        error={error}
        title="Something went wrong"
        onRetry={() => window.location.reload()}
      />
    </main>
  );
}
