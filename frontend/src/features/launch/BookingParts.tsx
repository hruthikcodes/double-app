import { Badge, Button, StatusBadge } from "@/components/ui";
import { formatDateTime, formatINR, formatNumber } from "@/lib/format";
import type { BookingDetail, LaunchPayout, Submission } from "@/lib/types";

import { submissionMediaUrl } from "./api";

const SUBMISSION_TEXT: Record<Submission["status"], string> = {
  pending: "Waiting for review",
  approved: "Approved",
  changes_requested: "Changes requested",
};

export function DraftView({ submission, compact, isDesign }: { submission: Submission; compact?: boolean; isDesign?: boolean }) {
  const what = isDesign ? "Design" : "Draft";
  return (
    <div className="rounded-2xl bg-cream p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-bold">
          {what} {submission.version} <span className="font-normal text-muted">· {formatDateTime(submission.created_at)}</span>
        </p>
        <StatusBadge
          status={submission.status === "approved" ? "accepted" : submission.status === "pending" ? "pending" : "declined"}
          label={SUBMISSION_TEXT[submission.status]}
        />
      </div>
      {!compact && submission.media_count > 0 && (
        <div className="mb-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {Array.from({ length: submission.media_count }, (_, i) => (
            <a key={i} href={submissionMediaUrl(submission.id, i)} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-xl border border-line bg-paper">
              <img src={submissionMediaUrl(submission.id, i)} alt={`${what} ${submission.version}, image ${i + 1}`} className="aspect-square w-full object-cover" />
            </a>
          ))}
        </div>
      )}
      {submission.caption && <p className="whitespace-pre-line text-sm">{submission.caption}</p>}
      {submission.designer_handle && <p className="mt-2 text-xs text-muted">Design by @{submission.designer_handle}, approved by the brand</p>}
      {submission.media_link && (
        <a href={submission.media_link} target="_blank" rel="noreferrer noopener" className="mt-2 block truncate text-sm text-forest underline">
          {submission.media_link}
        </a>
      )}
      {submission.feedback && (
        <p className="mt-3 rounded-xl bg-paper px-3 py-2 text-sm">
          <span className="font-semibold">Feedback:</span> {submission.feedback}
        </p>
      )}
    </div>
  );
}

export function Timeline({ entries }: { entries: BookingDetail["timeline"] }) {
  if (entries.length === 0) return <p className="text-sm text-muted">Nothing yet.</p>;
  return (
    <ol className="relative flex flex-col gap-4 border-l border-line pl-5">
      {entries.map((e, i) => (
        <li key={`${e.at}-${i}`} className="relative">
          <span className="absolute -left-[1.6rem] top-1.5 h-2.5 w-2.5 rounded-full bg-forest" aria-hidden />
          <p className="text-sm font-semibold">{e.action}</p>
          <p className="text-xs text-muted">
            {formatDateTime(e.at)}
            {e.actor ? ` · ${e.actor}` : ""}
          </p>
          {e.note && <p className="mt-0.5 text-sm">{e.note}</p>}
        </li>
      ))}
    </ol>
  );
}

export function PaymentsList({
  payouts,
  isDesign,
  onConfirm,
  confirmingId,
  onUndo,
}: {
  payouts: LaunchPayout[];
  isDesign?: boolean;
  onConfirm?: (p: LaunchPayout) => void;
  confirmingId?: string | null;
  /** Only for the NextBanyan team. */
  onUndo?: (p: LaunchPayout) => void;
}) {
  if (payouts.length === 0) return <p className="text-sm text-muted">No payments yet.</p>;
  return (
    <ul className="divide-y divide-line">
      {payouts.map((p) => (
        <li key={p.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
          <div>
            <p className="font-bold">
              {formatINR(p.amount_paise)} <span className="font-normal text-muted">{p.kind === "bonus" ? "bonus" : isDesign ? "design fee" : "base fee"}</span>
            </p>
            <p className="text-xs text-muted">
              Ref {p.reference} · {formatDateTime(p.paid_at)}
            </p>
          </div>
          <div className="flex items-center gap-2">
            {p.confirmed_at ? (
              <Badge tone="green">Received</Badge>
            ) : onConfirm ? (
              <Button size="sm" variant="secondary" loading={confirmingId === p.id} onClick={() => onConfirm(p)}>
                I received it
              </Button>
            ) : (
              <Badge tone="warn">Not confirmed yet</Badge>
            )}
            {onUndo && (
              <Button size="sm" variant="ghost" onClick={() => onUndo(p)}>
                Undo
              </Button>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}

export function MetricsLine({ booking }: { booking: BookingDetail }) {
  const m = booking.metrics;
  if (!m.submitted_at) return <p className="text-sm text-muted">The page sends views, reach and shares from their insights a day after posting.</p>;
  return (
    <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
      {(
        [
          ["Views", m.views],
          ["Reach", m.reach],
          ["Shares", m.shares],
          ["Likes", m.likes],
        ] as const
      ).map(([label, value]) => (
        <div key={label} className="rounded-2xl bg-cream px-3 py-2">
          <dt className="text-xs text-muted">{label}</dt>
          <dd className="font-bold tabular-nums">{value != null ? formatNumber(value) : "—"}</dd>
        </div>
      ))}
      <p className="col-span-full text-xs text-muted">
        {m.from_instagram
          ? `Read from Instagram ${formatDateTime(m.confirmed_at)}`
          : m.confirmed_at
            ? `Confirmed by NextBanyan ${formatDateTime(m.confirmed_at)}`
            : `Reported ${formatDateTime(m.submitted_at)}; not checked yet`}
      </p>
    </dl>
  );
}
