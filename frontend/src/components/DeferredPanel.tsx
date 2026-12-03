import { Component, Suspense, type ReactNode } from "react";

export class DeferredPanel extends Component<{ label: string; children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    if (this.state.failed) return <section className="panel lower-card" role="alert">
      <p>Unable to load {this.props.label}. Other workspaces remain available.</p>
      <button type="button" onClick={() => window.location.reload()}>Reload interface</button>
    </section>;
    return <Suspense fallback={<p role="status">Loading {this.props.label}…</p>}>{this.props.children}</Suspense>;
  }
}
