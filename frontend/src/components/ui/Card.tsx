import clsx from "clsx";
import type { HTMLAttributes, ReactNode } from "react";
import { Link } from "react-router";

export function Card({ className, ...rest }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={clsx("rounded-[var(--radius-card)] border border-line/70 bg-paper p-5 shadow-[var(--shadow-card)]", className)}
      {...rest}
    />
  );
}

/** A card that is only a list: its rows go from edge to edge. */
export function CardList({ children }: { children: ReactNode }) {
  return (
    <div className="overflow-hidden rounded-[var(--radius-card)] border border-line/70 bg-paper shadow-[var(--shadow-card)]">
      <ul className="divide-y divide-line [&>li>:is(a,button)]:focus-visible:-outline-offset-2">{children}</ul>
    </div>
  );
}

export function CardHeader({
  title,
  description,
  action,
  as: Heading = "h2",
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  as?: "h2" | "h3";
}) {
  return (
    <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0">
        <Heading className="text-lg font-bold tracking-tight">{title}</Heading>
        {description && <p className="mt-0.5 text-sm text-muted">{description}</p>}
      </div>
      {action}
    </div>
  );
}

/** Above a page's title: up to the list it belongs to. */
export function BackLink({ to, children }: { to: string; children: ReactNode }) {
  return (
    <Link to={to} className="mb-3 inline-block text-sm font-semibold text-forest hover:underline">
      ← {children}
    </Link>
  );
}

export function PageHeader({
  title,
  description,
  action,
  eyebrow,
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  eyebrow?: ReactNode;
}) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0 flex-1 basis-80">
        {eyebrow && <p className="mb-1 text-sm font-semibold text-forest">{eyebrow}</p>}
        <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-muted">{description}</p>}
      </div>
      {action && <div className="flex flex-wrap items-center gap-2">{action}</div>}
    </header>
  );
}

export function Stat({ label, value, hint }: { label: ReactNode; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="rounded-2xl bg-cream px-3 py-3 sm:px-4">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="mt-0.5 text-lg font-extrabold tracking-tight sm:text-xl">{value}</dd>
      {hint && <dd className="text-xs text-muted">{hint}</dd>}
    </div>
  );
}
