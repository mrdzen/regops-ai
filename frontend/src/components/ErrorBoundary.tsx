// Catches a render error in one page so it shows a message instead of blanking the whole app. `Layout` keys it by
// the path, so moving to another page starts with a fresh boundary.
import { Component, type ErrorInfo, type ReactNode } from "react";
import { ErrorNote } from "./States";

interface Props {
  children: ReactNode;
}

interface State {
  error: Error | null;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("page render failed", error, info.componentStack);
  }

  render(): ReactNode {
    if (this.state.error)
      return (
        <ErrorNote
          message={`This page could not be shown: ${this.state.error.message}`}
          onRetry={() => this.setState({ error: null })}
        />
      );
    return this.props.children;
  }
}
