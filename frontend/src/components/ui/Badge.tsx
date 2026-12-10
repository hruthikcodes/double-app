import clsx from "clsx";
import type { ReactNode } from "react";

export type Tone = "neutral" | "green" | "lime" | "coral" | "dark" | "warn";

const TONES: Record<Tone, string> = {
  neutral: "bg-cream text-ink ring-1 ring-inset ring-line",
  green: "bg-mint text-forest",
  lime: "bg-lime-soft text-ink",
  coral: "bg-coral-soft text-danger",
  dark: "bg-ink text-cream",
  warn: "bg-warn-soft text-warn",
};

export function Badge({ tone = "neutral", children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  return (
    <span
      className={clsx(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-bold",
        TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

const STATUS_TONES: Record<string, Tone> = {
  verified: "green",
  active: "green",
  accepted: "green",
  paid: "green",
  redeemed: "green",
  pending: "warn",
  proposed: "lime",
  countered: "lime",
  issued: "lime",
  draft: "neutral",
  paused: "warn",
  flagged: "coral",
  rejected: "coral",
  declined: "coral",
  refunded: "coral",
  suspended: "coral",
  void: "neutral",
  withdrawn: "neutral",
  ended: "neutral",
  completed: "dark",
  cancelled: "neutral",
  expired: "neutral",
};

export function StatusBadge({ status, label }: { status: string; label?: string }) {
  const text = label ?? status.replace(/_/g, " ");
  return <Badge tone={STATUS_TONES[status] ?? "neutral"}>{text.charAt(0).toUpperCase() + text.slice(1)}</Badge>;
}
