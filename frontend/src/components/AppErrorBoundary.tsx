/**
 * App-level React error boundary (production polish P4): a render-time throw
 * in any route (e.g. a malformed capability-report dict) used to crash the
 * whole app to a white screen. The boundary catches it, shows the reason with
 * a reload affordance, and lets the operator recover without a full refresh
 * loop. Lives OUTSIDE the router so a router-level throw is covered too.
 */
import { Component, type ErrorInfo, type ReactNode } from "react";

interface State {
  error: Error | null;
}

export class AppErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    // Preserve the component stack in the console for diagnosis.
    console.error("Agora render error", error, info.componentStack);
  }

  render() {
    if (this.state.error !== null) {
      return (
        <div className="card" role="alert" data-testid="app-error-boundary">
          <h1>Something went wrong</h1>
          <p>
            The page failed to render{this.state.error.message ? `: ${this.state.error.message}` : "."}
          </p>
          <p className="muted">
            Committed server data is safe. Unsaved drafts on this page may be
            lost, and reloading restarts the session — it does not guarantee
            sign-in is still valid.
          </p>
          <button className="btn btn-primary" onClick={() => this.setState({ error: null })}>
            Try rendering again
          </button>{" "}
          <button className="btn" onClick={() => window.location.reload()}>
            Reload
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
