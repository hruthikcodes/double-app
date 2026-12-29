import clsx from "clsx";
import { useState } from "react";

import {
  Alert,
  Badge,
  Button,
  Card,
  Dialog,
  EmptyState,
  PageHeader,
  Pager,
  QueryState,
  StatusBadge,
  TextAreaField,
  useToast,
} from "@/components/ui";
import { useAdminRedemptions, useReview } from "@/features/redeem/api";
import { errorMessage } from "@/lib/api";
import { formatDateTime, formatINR } from "@/lib/format";
import { FLAG_LABELS, type Redemption, type RedemptionStatus } from "@/lib/types";

const TABS: { value: RedemptionStatus | ""; label: string }[] = [
  { value: "flagged", label: "Needs review" },
  { value: "pending", label: "Pending" },
  { value: "rejected", label: "Rejected" },
  { value: "", label: "All" },
];

function seconds(from: string, to: string): string {
  const s = Math.round((new Date(to).getTime() - new Date(from).getTime()) / 1000);
  if (s < 120) return `${s} s`;
  if (s < 7200) return `${Math.round(s / 60)} min`;
  return `${Math.round(s / 3600)} h`;
}

function ReviewDialog({ r, decision, onClose }: { r: Redemption; decision: "approve" | "reject"; onClose: () => void }) {
  const review = useReview();
  const toast = useToast();
  const [note, setNote] = useState("");
  return (
    <Dialog
      open
      onClose={onClose}
      title={decision === "approve" ? `Approve bill ${r.bill_number}?` : `Reject bill ${r.bill_number}?`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant={decision === "approve" ? "primary" : "danger"}
            loading={review.isPending}
            disabled={decision === "reject" && !note.trim()}
            onClick={() =>
              review.mutate(
                { id: r.id, decision, note: note.trim() || null },
                {
                  onSuccess: (res) => {
                    toast.success(
                      decision === "reject"
                        ? "Rejected. It won't count toward any totals."
                        : res.status === "verified"
                          ? "Approved and verified."
                          : "Approved. It will be verified when the refund window ends.",
                    );
                    onClose();
                  },
                },
              )
            }
          >
            {decision === "approve" ? "Approve" : "Reject"}
          </Button>
        </>
      }
    >
      <p>
        {decision === "approve"
          ? "The bill counts once its refund window has passed."
          : "The bill won't count toward commission, NextBanyan fees or invoices. The owner is notified."}
      </p>
      {review.isError && (
        <div className="mt-3">
          <Alert tone="error">{errorMessage(review.error)}</Alert>
        </div>
      )}
      <div className="mt-3 text-ink">
        <TextAreaField
          label={decision === "reject" ? "Reason (sent to the owner)" : "Note"}
          optional={decision === "approve"}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={500}
        />
      </div>
    </Dialog>
  );
}

export default function AdminFlagsPage() {
  const [status, setStatus] = useState<RedemptionStatus | "">("flagged");
  const [page, setPage] = useState(1);
  const [reviewing, setReviewing] = useState<{ r: Redemption; decision: "approve" | "reject" } | null>(null);
  const query = useAdminRedemptions({ status, page });

  return (
    <>
      <PageHeader
        title="Flagged redemptions"
        description="Bills that tripped a fraud check. Approve them so they're verified after the refund window, or reject them."
      />
      <div role="tablist" aria-label="Status" className="mb-4 flex w-fit flex-wrap gap-1 rounded-full bg-paper p-1 ring-1 ring-line">
        {TABS.map((t) => (
          <button
            key={t.label}
            role="tab"
            aria-selected={status === t.value}
            className={clsx("rounded-full px-3.5 py-1.5 text-sm font-semibold", status === t.value ? "bg-ink text-cream" : "hover:bg-mint/60")}
            onClick={() => {
              setStatus(t.value);
              setPage(1);
            }}
          >
            {t.label}
          </button>
        ))}
      </div>
      <QueryState query={query}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState title={status === "flagged" ? "Nothing to review" : "No redemptions"} />
          ) : (
            <>
              <ul className="flex flex-col gap-4">
                {data.items.map((r) => (
                  <li key={r.id}>
                    <Card>
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div>
                          <p className="font-bold">
                            {r.business_name} · bill {r.bill_number} · {formatINR(r.bill_amount_paise)}
                          </p>
                          <p className="text-sm text-muted">
                            {r.campaign_title} · {r.branch_name} · @{r.influencer_handle}
                          </p>
                        </div>
                        <StatusBadge status={r.status} />
                      </div>
                      {r.flag_reasons.length > 0 && (
                        <ul className="mt-3 flex flex-wrap gap-2">
                          {r.flag_reasons.map((f) => (
                            <li key={f}>
                              <Badge tone="coral">{FLAG_LABELS[f] ?? f}</Badge>
                            </li>
                          ))}
                        </ul>
                      )}
                      <dl className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
                        <div>
                          <dt className="text-muted">Code</dt>
                          <dd className="font-mono font-semibold">{r.code}</dd>
                        </div>
                        <div>
                          <dt className="text-muted">Issued → redeemed</dt>
                          <dd className="font-semibold">{seconds(r.code_issued_at, r.created_at)}</dd>
                        </div>
                        <div>
                          <dt className="text-muted">Redeemed</dt>
                          <dd className="font-semibold">{formatDateTime(r.created_at)}</dd>
                        </div>
                        <div>
                          <dt className="text-muted">By</dt>
                          <dd className="font-semibold">{r.redeemed_by_name ?? "—"}</dd>
                        </div>
                        <div>
                          <dt className="text-muted">Commission</dt>
                          <dd className="font-semibold">{formatINR(r.commission_paise)}</dd>
                        </div>
                        <div>
                          <dt className="text-muted">NextBanyan fee</dt>
                          <dd className="font-semibold">{formatINR(r.double_fee_paise)}</dd>
                        </div>
                        <div className="col-span-2">
                          <dt className="text-muted">Refund window ends</dt>
                          <dd className="font-semibold">{formatDateTime(r.refund_deadline)}</dd>
                        </div>
                      </dl>
                      {r.notes && <p className="mt-3 rounded-xl bg-cream px-3 py-2 text-sm">Note: {r.notes}</p>}
                      {r.status === "flagged" && (
                        <div className="mt-4 flex flex-wrap gap-2">
                          <Button size="sm" onClick={() => setReviewing({ r, decision: "approve" })}>
                            Approve
                          </Button>
                          <Button size="sm" variant="danger" onClick={() => setReviewing({ r, decision: "reject" })}>
                            Reject
                          </Button>
                        </div>
                      )}
                    </Card>
                  </li>
                ))}
              </ul>
              <Pager page={page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
      {reviewing && <ReviewDialog r={reviewing.r} decision={reviewing.decision} onClose={() => setReviewing(null)} />}
    </>
  );
}
