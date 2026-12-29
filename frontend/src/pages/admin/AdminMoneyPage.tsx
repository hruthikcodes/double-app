import { type ReactNode, useState } from "react";
import { Link } from "react-router";

import {
  Alert,
  Badge,
  Button,
  Card,
  CardList,
  EmptyState,
  FormDialog,
  PageHeader,
  Pager,
  QueryState,
  SearchField,
  Stat,
  Tabs,
  TextField,
  type Tone,
  useToast,
} from "@/components/ui";
import { useMoney, useOnlinePayments, useOwed, useRefundDone } from "@/features/money/api";
import { type RecordedPayment, UndoPaymentDialog } from "@/features/money/UndoPaymentDialog";
import { formatDate, formatDateTime, formatINR, formatPeriod } from "@/lib/format";
import type { MoneyKind, MoneyMovement, OnlinePaymentRow } from "@/lib/types";
import { useListParams } from "@/lib/useListParams";

type View = "" | "owed" | "online";
const VIEWS: { value: View; label: string }[] = [
  { value: "", label: "Payments" },
  { value: "owed", label: "Still owed" },
  { value: "online", label: "Online payments" },
];

/** What each kind of payment is called on its own, and in a list. */
const KINDS: Record<MoneyKind, { label: string; hint: string; what: (m: MoneyMovement) => string }> = {
  received: { label: "From brands", hint: "For Launch Campaigns", what: (m) => `from ${m.business_name}` },
  invoice: { label: "Fees on bills", hint: "Paid invoices", what: (m) => `from ${m.business_name}` },
  returned: { label: "Back to brands", hint: "Refunded", what: (m) => `back to ${m.business_name}` },
  page: { label: "To pages", hint: "For posts and designs", what: (m) => `to @${m.handle}` },
  creator: { label: "Business to creator", hint: "Paid by businesses themselves", what: (m) => `from ${m.business_name} to @${m.handle}` },
};
const KIND_ORDER: MoneyKind[] = ["received", "invoice", "returned", "page", "creator"];

const about = (m: MoneyMovement) => (m.kind === "creator" ? `For ${formatPeriod(m.about)}` : m.kind === "invoice" ? `Invoice ${m.about}` : m.about);

function Payments() {
  const { get, set, page, setPage } = useListParams();
  const kind = get("kind") as MoneyKind | "";
  const q = get("q");
  const start = get("start");
  const end = get("end");
  const money = useMoney({ kind, q, start, end, page });
  const [undoing, setUndoing] = useState<RecordedPayment | null>(null);
  const filtered = !!(kind || q || start || end);

  return (
    <>
      <div className="mb-4 grid grid-cols-2 items-end gap-3 sm:flex sm:flex-wrap">
        <div className="col-span-2 sm:min-w-44 sm:max-w-xs sm:flex-1">
          <SearchField label="Search payments" placeholder="Business, @page or reference" value={q} onChange={(value) => set({ q: value })} />
        </div>
        <TextField label="From" type="date" className="sm:w-40" value={start} max={end || undefined} onChange={(e) => set({ start: e.target.value })} />
        <TextField label="To" type="date" className="sm:w-40" value={end} min={start || undefined} onChange={(e) => set({ end: e.target.value })} />
      </div>
      <QueryState query={money}>
        {(data) => (
          <>
            <Card>
              <dl className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
                {KIND_ORDER.map((k) => (
                  <Stat key={k} label={KINDS[k].label} value={formatINR(data.totals[k] ?? 0)} hint={KINDS[k].hint} />
                ))}
              </dl>
            </Card>
            <div className="my-4">
              <Tabs
                label="Kind of payment"
                tabs={[{ value: "" as MoneyKind | "", label: "All" }, ...KIND_ORDER.map((k) => ({ value: k, label: KINDS[k].label }))]}
                value={kind}
                onChange={(value) => set({ kind: value })}
              />
            </div>
            {data.items.length === 0 ? (
              <EmptyState
                title={filtered ? "No payments found" : "No payments yet"}
                description={filtered ? undefined : "Every payment anyone records, and every online payment, shows up here."}
              />
            ) : (
              <>
                <CardList>
                  {data.items.map((m) => (
                    <li key={`${m.kind}:${m.id}`} className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
                      <div className="min-w-0 flex-1 basis-60">
                        <p>
                          <span className="font-bold">{formatINR(m.amount_paise)}</span> {KINDS[m.kind].what(m)}
                        </p>
                        <p className="break-words text-sm text-muted">
                          <Link to={m.kind === "creator" ? `${m.link}?tab=money` : m.link} className="font-semibold text-forest hover:underline">
                            {about(m)}
                          </Link>{" "}
                          · {formatDate(m.at)}
                          {m.reference && ` · Ref ${m.reference}`}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        {m.confirmed_at && <Badge tone="green">Confirmed</Badge>}
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => setUndoing({ kind: m.kind, id: m.id, what: `${formatINR(m.amount_paise)} ${KINDS[m.kind].what(m)}` })}
                        >
                          Undo
                        </Button>
                      </div>
                    </li>
                  ))}
                </CardList>
                <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
              </>
            )}
          </>
        )}
      </QueryState>
      {undoing && <UndoPaymentDialog payment={undoing} onClose={() => setUndoing(null)} />}
    </>
  );
}

function Amount({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="sm:text-right">
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="font-bold tabular-nums">{children}</dd>
    </div>
  );
}

function Owed() {
  const owed = useOwed();
  return (
    <QueryState query={owed}>
      {(rows) =>
        rows.length === 0 ? (
          <EmptyState title="Nobody owes anything" description="Unpaid commission, unpaid invoices and fees without an invoice show up here." />
        ) : (
          <CardList>
            {rows.map((r) => (
              <li key={r.business_id}>
                <Link
                  to={`/admin/businesses/${r.business_id}?tab=money`}
                  className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 hover:bg-cream"
                >
                  <span className="font-bold">{r.business_name}</span>
                  <dl className="grid w-full grid-cols-3 gap-4 text-sm sm:w-auto">
                    <Amount label="To creators">{formatINR(r.commission_paise)}</Amount>
                    <Amount label="Our invoices">{formatINR(r.invoices_paise)}</Amount>
                    <Amount label="Not invoiced yet">{formatINR(r.unbilled_fees_paise)}</Amount>
                  </dl>
                </Link>
              </li>
            ))}
          </CardList>
        )
      }
    </QueryState>
  );
}

function RefundDialog({ payment: p, onClose }: { payment: OnlinePaymentRow; onClose: () => void }) {
  const [reference, setReference] = useState("");
  const done = useRefundDone(p.id);
  const toast = useToast();
  return (
    <FormDialog
      title={`Did you send ${formatINR(p.amount_paise)} back?`}
      submitLabel="Yes, it's refunded"
      disabled={!reference.trim()}
      loading={done.isPending}
      error={done.error}
      onClose={onClose}
      onSubmit={() =>
        done.mutate(
          { reference: reference.trim() },
          {
            onSuccess: () => {
              toast.success("Refund recorded.");
              onClose();
            },
          },
        )
      }
    >
      <p className="text-muted">
        First refund payment <span className="break-all font-mono text-ink">{p.payment_id}</span> in the Razorpay dashboard. This only records
        that you did.
      </p>
      <TextField
        label="Refund reference"
        hint="Razorpay shows it after the refund. It starts with rfnd_."
        maxLength={120}
        value={reference}
        onChange={(e) => setReference(e.target.value)}
      />
    </FormDialog>
  );
}

function onlineState(p: OnlinePaymentRow): { label: string; tone: Tone } {
  if (p.refunded_at) return { label: "Refunded", tone: "neutral" };
  if (p.problem) return { label: "Refund due", tone: "coral" };
  if (p.status === "paid") return { label: "Paid", tone: "green" };
  return p.status === "open" ? { label: "Not paid yet", tone: "warn" } : { label: "Closed", tone: "neutral" };
}

function Online() {
  const { get, set, page, setPage } = useListParams();
  const refundDue = get("show") === "refunds";
  const payments = useOnlinePayments({ refund_due: refundDue, page });
  const [refunding, setRefunding] = useState<OnlinePaymentRow | null>(null);
  return (
    <>
      <div className="mb-4">
        <Tabs
          label="Online payments"
          tabs={[
            { value: "", label: "All" },
            { value: "refunds", label: "Refund due" },
          ]}
          value={refundDue ? "refunds" : ""}
          onChange={(value) => set({ show: value })}
        />
      </div>
      <QueryState query={payments}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={refundDue ? "No refunds due" : "No online payments yet"}
              description={
                refundDue
                  ? "When someone pays online for something that was already paid, it shows up here."
                  : "Payments through Razorpay show up here once online payments are set up."
              }
            />
          ) : (
            <>
              <CardList>
                {data.items.map((p) => (
                  <li key={p.id} className="px-5 py-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="min-w-0 flex-1 basis-60">
                        <p>
                          <span className="font-bold">{formatINR(p.amount_paise)}</span> from {p.paid_by}
                        </p>
                        <p className="break-words text-sm text-muted">
                          {p.link ? (
                            <Link to={p.link} className="font-semibold text-forest hover:underline">
                              {p.about}
                            </Link>
                          ) : (
                            p.about
                          )}{" "}
                          · {formatDateTime(p.paid_at ?? p.created_at)}
                          {p.method && ` · ${p.method}`}
                          {p.payment_id && ` · ${p.payment_id}`}
                        </p>
                        {p.refunded_at && (
                          <p className="text-sm text-muted">
                            Refunded {formatDate(p.refunded_at)} · {p.refund_reference}
                          </p>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        {p.is_test && <Badge>Test</Badge>}
                        <Badge tone={onlineState(p).tone}>{onlineState(p).label}</Badge>
                        {p.problem && !p.refunded_at && (
                          <Button size="sm" onClick={() => setRefunding(p)}>
                            I've refunded it
                          </Button>
                        )}
                      </div>
                    </div>
                    {p.problem && !p.refunded_at && (
                      <div className="mt-3">
                        <Alert tone="warn">{p.problem}</Alert>
                      </div>
                    )}
                  </li>
                ))}
              </CardList>
              <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
      {refunding && <RefundDialog payment={refunding} onClose={() => setRefunding(null)} />}
    </>
  );
}

const DESCRIPTION: Record<View, string> = {
  "": "Every payment on NextBanyan. Undo one if it was recorded by mistake.",
  owed: "Businesses that still have something to pay, the most first.",
  online: "What people paid through Razorpay, and money that has to go back.",
};

export default function AdminMoneyPage() {
  const { get, replace } = useListParams();
  const view = get("view") as View;
  return (
    <>
      <PageHeader title="Payments" description={DESCRIPTION[view]} />
      <div className="mb-5">
        <Tabs label="What to show" tabs={VIEWS} value={view} onChange={(value) => replace({ view: value })} />
      </div>
      {view === "owed" ? <Owed /> : view === "online" ? <Online /> : <Payments />}
    </>
  );
}
