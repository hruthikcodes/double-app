import { type ReactNode, useState } from "react";
import { Link } from "react-router";

import {
  Badge,
  Button,
  CardList,
  EmptyState,
  FormDialog,
  PageHeader,
  Pager,
  QueryState,
  ReasonDialog,
  SearchField,
  StatusBadge,
  Tabs,
  TextAreaField,
  TextField,
  useToast,
} from "@/components/ui";
import { useBills, useCancelBill, useCorrectBill, useReview } from "@/features/redeem/api";
import { formatBps, formatDateTime, formatINR, paiseToRupeesInput, rupeesToPaise } from "@/lib/format";
import { FLAG_LABELS, type Redemption, type RedemptionStatus } from "@/lib/types";
import { useListParams } from "@/lib/useListParams";

const TABS: { value: RedemptionStatus | ""; label: string }[] = [
  { value: "", label: "All" },
  { value: "flagged", label: "Needs review" },
  { value: "pending", label: "Pending" },
  { value: "verified", label: "Verified" },
  { value: "refunded", label: "Refunded" },
  { value: "rejected", label: "Rejected" },
];

function howLong(from: string, to: string): string {
  const s = Math.round((new Date(to).getTime() - new Date(from).getTime()) / 1000);
  if (s < 120) return `${s} s`;
  if (s < 7200) return `${Math.round(s / 60)} min`;
  return `${Math.round(s / 3600)} h`;
}

type DialogProps = { bill: Redemption; onClose: () => void };

function ReviewDialog({ bill: r, onClose, decision }: DialogProps & { decision: "approve" | "reject" }) {
  const review = useReview();
  const toast = useToast();
  const [note, setNote] = useState("");
  const rejecting = decision === "reject";
  return (
    <FormDialog
      title={`${rejecting ? "Reject" : "Approve"} bill ${r.bill_number}?`}
      submitLabel={rejecting ? "Reject" : "Approve"}
      danger={rejecting}
      disabled={rejecting && !note.trim()}
      loading={review.isPending}
      error={review.error}
      onClose={onClose}
      onSubmit={() =>
        review.mutate(
          { id: r.id, decision, note: note.trim() || null },
          {
            onSuccess: (saved) => {
              toast.success(
                rejecting
                  ? "Rejected. It won't count toward any totals."
                  : saved.status === "verified"
                    ? "Approved and verified."
                    : "Approved. It will be verified when the refund window ends.",
              );
              onClose();
            },
          },
        )
      }
    >
      <p className="text-muted">
        {rejecting
          ? "The bill won't count toward commission, NextBanyan fees or invoices. The owner is notified."
          : "The bill counts once its refund window has passed."}
      </p>
      <TextAreaField
        label={rejecting ? "Reason (sent to the owner)" : "Note"}
        optional={!rejecting}
        value={note}
        onChange={(e) => setNote(e.target.value)}
        maxLength={500}
      />
    </FormDialog>
  );
}
const ApproveDialog = (props: DialogProps) => <ReviewDialog {...props} decision="approve" />;
const RejectDialog = (props: DialogProps) => <ReviewDialog {...props} decision="reject" />;

function CorrectDialog({ bill: r, onClose }: DialogProps) {
  const [number, setNumber] = useState(r.bill_number);
  const [amount, setAmount] = useState(paiseToRupeesInput(r.bill_amount_paise));
  const [reason, setReason] = useState("");
  const correct = useCorrectBill();
  const toast = useToast();
  const paise = rupeesToPaise(amount);
  const changes = {
    ...(number.trim() !== r.bill_number && { bill_number: number.trim() }),
    ...(paise && paise !== r.bill_amount_paise && { bill_amount_paise: paise }),
  };
  return (
    <FormDialog
      title={`Correct bill ${r.bill_number}`}
      submitLabel="Save correction"
      disabled={!number.trim() || !paise || !Object.keys(changes).length || reason.trim().length < 3}
      loading={correct.isPending}
      error={correct.error}
      onClose={onClose}
      onSubmit={() =>
        correct.mutate(
          { id: r.id, ...changes, reason: reason.trim() },
          {
            onSuccess: () => {
              toast.success("Bill corrected. Both sides have been told.");
              onClose();
            },
          },
        )
      }
    >
      <p className="text-muted">
        For a typing mistake at the counter. The {formatBps(r.commission_bps)} commission and our fee are worked out again.
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="Bill number" maxLength={40} value={number} onChange={(e) => setNumber(e.target.value)} />
        <TextField
          label="Amount"
          prefix="₹"
          inputMode="decimal"
          error={paise ? undefined : "Enter the amount in rupees."}
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
        />
      </div>
      <TextAreaField
        label="Reason"
        hint="The business and the creator both see it."
        rows={2}
        maxLength={500}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
      />
    </FormDialog>
  );
}

function CancelDialog({ bill: r, onClose }: DialogProps) {
  const cancel = useCancelBill();
  const toast = useToast();
  return (
    <ReasonDialog
      title={`Cancel bill ${r.bill_number}?`}
      submitLabel="Cancel bill"
      hint="The business and the creator both see it."
      loading={cancel.isPending}
      error={cancel.error}
      onClose={onClose}
      onSubmit={(reason) =>
        cancel.mutate(
          { id: r.id, reason },
          {
            onSuccess: () => {
              toast.success("Bill cancelled. Both sides have been told.");
              onClose();
            },
          },
        )
      }
    >
      It stops counting toward commission and our fees, also if it was already verified. This can't be undone.
    </ReasonDialog>
  );
}

const DIALOGS = { approve: ApproveDialog, reject: RejectDialog, correct: CorrectDialog, cancel: CancelDialog };
type DialogName = keyof typeof DIALOGS;

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-muted">{label}</dt>
      <dd className="font-semibold">{children}</dd>
    </div>
  );
}

function BillRow({ bill: r, onAct }: { bill: Redemption; onAct: (dialog: DialogName) => void }) {
  const flagged = r.status === "flagged";
  const open = flagged || r.status === "pending" || r.status === "verified";
  return (
    <li className="px-5 py-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-60">
          <p>
            <span className="font-bold">{formatINR(r.bill_amount_paise)}</span>{" "}
            <span className="text-muted">
              · bill {r.bill_number} · {r.business_name}, {r.branch_name}
            </span>
          </p>
          <p className="text-sm text-muted">
            <Link to={`/app/deals/${r.deal_id}`} className="font-semibold text-forest hover:underline">
              @{r.influencer_handle}
            </Link>{" "}
            in{" "}
            <Link to={`/admin/campaigns/${r.campaign_id}`} className="font-semibold text-forest hover:underline">
              {r.campaign_title}
            </Link>{" "}
            · {formatDateTime(r.created_at)}
          </p>
        </div>
        <StatusBadge status={r.status} />
      </div>
      {r.flag_reasons.length > 0 && (
        <ul className="mt-3 flex flex-wrap gap-2">
          {r.flag_reasons.map((f) => (
            <li key={f}>
              <Badge tone={flagged ? "coral" : "neutral"}>{FLAG_LABELS[f] ?? f}</Badge>
            </li>
          ))}
        </ul>
      )}
      <details className="mt-2 text-sm" open={flagged}>
        <summary className="cursor-pointer font-semibold text-forest">{open ? "Details and corrections" : "Details"}</summary>
        <dl className="mt-2 grid grid-cols-2 gap-3 rounded-2xl bg-cream p-4 sm:grid-cols-4">
          <Fact label="Code">
            <Link to={`/admin/codes?q=${r.code}`} className="font-mono text-forest underline">
              {r.code}
            </Link>
          </Fact>
          <Fact label="Got the code → used it">{howLong(r.code_issued_at, r.created_at)}</Fact>
          <Fact label="Entered by">{r.redeemed_by_name ?? "—"}</Fact>
          <Fact label="Refund window ends">{formatDateTime(r.refund_deadline)}</Fact>
          <Fact label="Commission">
            {formatINR(r.commission_paise)} ({formatBps(r.commission_bps)})
          </Fact>
          <Fact label="NextBanyan fee">{r.pricing_plan === "subscription" ? "On a subscription" : formatINR(r.double_fee_paise)}</Fact>
          {r.verified_at && <Fact label="Verified">{formatDateTime(r.verified_at)}</Fact>}
          {r.refunded_at && <Fact label="Refunded">{formatDateTime(r.refunded_at)}</Fact>}
          {r.rejected_at && <Fact label="Rejected">{formatDateTime(r.rejected_at)}</Fact>}
          {r.notes && (
            <div className="col-span-2 sm:col-span-4">
              <Fact label="Note">{r.notes}</Fact>
            </div>
          )}
        </dl>
        {open && (
          <div className="mt-3 flex flex-wrap gap-2">
            {flagged && (
              <>
                <Button size="sm" onClick={() => onAct("approve")}>
                  Approve
                </Button>
                <Button size="sm" variant="danger" onClick={() => onAct("reject")}>
                  Reject
                </Button>
              </>
            )}
            <Button size="sm" variant="secondary" onClick={() => onAct("correct")}>
              Correct
            </Button>
            {!flagged && (
              <Button size="sm" variant="ghost" onClick={() => onAct("cancel")}>
                Cancel bill
              </Button>
            )}
          </div>
        )}
      </details>
    </li>
  );
}

export default function AdminBillsPage() {
  const { get, set, page, setPage } = useListParams();
  const q = get("q");
  const status = get("status") as RedemptionStatus | "";
  const bills = useBills({ q, status, page });
  const [acting, setActing] = useState<{ bill: Redemption; dialog: DialogName } | null>(null);
  const ActDialog = acting && DIALOGS[acting.dialog];

  return (
    <>
      <PageHeader
        title="Bills"
        description="Every bill entered at a counter with a code. Check the ones that look odd, and correct mistakes."
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs label="Status" tabs={TABS} value={status} onChange={(value) => set({ status: value })} />
        <SearchField
          label="Search bills"
          placeholder="Bill, code, business or @creator"
          value={q}
          onChange={(value) => set({ q: value })}
        />
      </div>
      <QueryState query={bills}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={status === "flagged" && !q ? "Nothing to review" : q || status ? "No bills found" : "No bills yet"}
              description={q || status ? undefined : "A bill shows up here as soon as a counter enters it with a customer's code."}
            />
          ) : (
            <>
              <CardList>
                {data.items.map((r) => (
                  <BillRow key={r.id} bill={r} onAct={(dialog) => setActing({ bill: r, dialog })} />
                ))}
              </CardList>
              <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
      {ActDialog && <ActDialog bill={acting.bill} onClose={() => setActing(null)} />}
    </>
  );
}
