import type { UseQueryResult } from "@tanstack/react-query";
import type { ReactNode } from "react";

import { LogoMark } from "@/components/Logo";
import { errorMessage } from "@/lib/api";

import { Button } from "./Button";
import { PageSpinner } from "./Spinner";

export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center rounded-[var(--radius-card)] border border-dashed border-line bg-paper/60 px-6 py-10 text-center">
      <div className="mb-3 text-forest">{icon ?? <LogoMark className="h-10 w-auto opacity-80" />}</div>
      <h3 className="text-lg font-bold">{title}</h3>
      {description && <p className="mt-1 max-w-md text-sm text-muted">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-[var(--radius-card)] border border-coral/40 bg-coral-soft px-5 py-6 text-center">
      <p className="font-bold text-danger">We couldn't load this.</p>
      <p className="mt-1 text-sm text-ink">{errorMessage(error)}</p>
      {onRetry && (
        <Button variant="secondary" size="sm" className="mt-4" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

/** Renders loading / error / data states for a TanStack query. While a list loads another search,
 * filter or page, what's still there is dimmed (styles/index.css): it isn't the answer yet. */
export function QueryState<T>({
  query,
  children,
  loading,
}: {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
  loading?: ReactNode;
}) {
  if (query.isPending) return <>{loading ?? <PageSpinner />}</>;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  return (
    <>
      {query.isPlaceholderData && (
        <span data-outdated role="status" className="sr-only">
          Loading…
        </span>
      )}
      {children(query.data)}
    </>
  );
}

export function Alert({ tone = "info", title, children }: { tone?: "info" | "warn" | "error" | "success"; title?: ReactNode; children?: ReactNode }) {
  const styles = {
    info: "bg-mint/70 border-forest/20",
    success: "bg-lime-soft border-forest/20",
    warn: "bg-warn-soft border-warn/30",
    error: "bg-coral-soft border-coral/40",
  }[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`rounded-2xl border px-4 py-3 text-sm ${styles}`}>
      {title && <p className="font-bold">{title}</p>}
      {children && <div className={title ? "mt-0.5" : undefined}>{children}</div>}
    </div>
  );
}
