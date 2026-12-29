import { Component, type ErrorInfo, type ReactNode } from "react";

import { LogoMark } from "@/components/Logo";

type State = { error: Error | null };

/** After a deploy, an old tab can ask for page files that no longer exist. Say so plainly. */
function isStaleBundle(error: Error): boolean {
  return /dynamically imported module|Importing a module script failed|Loading chunk|Failed to fetch/i.test(error.message);
}

export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Unhandled UI error", error, info.componentStack);
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    const stale = isStaleBundle(error);
    return (
      <main id="main" className="mx-auto flex min-h-dvh max-w-md flex-col items-center justify-center px-6 text-center">
        <LogoMark className="h-14 w-auto" />
        <h1 className="mt-6 text-2xl font-extrabold tracking-tight">
          {stale ? "NextBanyan has been updated" : "Something went wrong"}
        </h1>
        <p className="mt-2 text-muted">
          {stale
            ? "Reload to get the latest version. Nothing you saved is lost."
            : "Sorry about that. Reload the page to try again; if it keeps happening, contact the NextBanyan team."}
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="rounded-full bg-ink px-5 py-3 font-semibold text-cream hover:bg-forest"
          >
            Reload
          </button>
          <a href="/" className="rounded-full border border-line bg-paper px-5 py-3 font-semibold hover:bg-mint/50">
            Home page
          </a>
        </div>
      </main>
    );
  }
}
