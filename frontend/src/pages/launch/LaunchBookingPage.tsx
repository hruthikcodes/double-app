import { useState } from "react";
import { Link, useParams } from "react-router";

import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  CopyButton,
  PageHeader,
  QueryState,
  SelectField,
  StatusBadge,
  TextAreaField,
  TextField,
  useToast,
} from "@/components/ui";
import { OpenCreatorButton } from "@/features/accounts/OpenAccountButton";
import { TeamLink } from "@/features/admin/TeamLink";
import { useMe } from "@/features/auth/api";
import {
  BOOKING_TONE,
  bookingInsightsUrl,
  bookingStatus,
  FLAG_TEXT,
  useBooking,
  useBookingAction,
  useLaunchBase,
  useRecordLaunchPayout,
} from "@/features/launch/api";
import { DraftView, MetricsLine, PaymentsList, Timeline } from "@/features/launch/BookingParts";
import { type RecordedPayment, UndoPaymentDialog } from "@/features/money/UndoPaymentDialog";
import { errorMessage } from "@/lib/api";
import { formatDateTime, formatINR, formatNumber, paiseToRupeesInput, rupeesToPaise } from "@/lib/format";
import { accountTypeLabel, type BookingDetail, type PayoutKind } from "@/lib/types";

function ReviewDraft({ booking }: { booking: BookingDetail }) {
  const action = useBookingAction(booking.id);
  const toast = useToast();
  const [feedback, setFeedback] = useState("");
  return (
    <div className="mt-4 flex flex-col gap-3">
      <TextAreaField
        label={booking.is_design ? "Feedback for the designer" : "Feedback for the page"}
        hint="Required when asking for changes. Be specific: they can resubmit straight away."
        value={feedback}
        onChange={(e) => setFeedback(e.target.value)}
      />
      <div className="flex flex-wrap gap-2">
        <Button
          loading={action.isPending && action.variables?.action === "review" && action.variables.decision === "approve"}
          onClick={() =>
            action.mutate(
              { action: "review", decision: "approve", feedback: feedback.trim() || null },
              { onSuccess: () => toast.success(booking.is_design ? "Approved. This wave's pages can use it now." : "Approved. The page posts in its window."), onError: (e) => toast.error(errorMessage(e)) },
            )
          }
        >
          {booking.is_design ? "Approve design" : "Approve draft"}
        </Button>
        <Button
          variant="secondary"
          disabled={!feedback.trim()}
          loading={action.isPending && action.variables?.action === "review" && action.variables.decision === "changes"}
          onClick={() =>
            action.mutate(
              { action: "review", decision: "changes", feedback: feedback.trim() },
              { onSuccess: () => toast.success("Sent back with your feedback."), onError: (e) => toast.error(errorMessage(e)) },
            )
          }
        >
          Ask for changes
        </Button>
      </div>
    </div>
  );
}

function ConversionsForm({ booking }: { booking: BookingDetail }) {
  const action = useBookingAction(booking.id);
  const toast = useToast();
  const [value, setValue] = useState(booking.conversions != null ? String(booking.conversions) : "");
  return (
    <form
      className="mt-3 flex flex-wrap items-end gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        action.mutate(
          { action: "conversions", conversions: Number(value) },
          { onSuccess: (b) => toast.success(b.bonus_status === "earned" ? "Recorded. The page earned its bonus." : "Results recorded."), onError: (err) => toast.error(errorMessage(err)) },
        );
      }}
    >
      <TextField label="Confirmed results from this post" inputMode="numeric" className="w-60" value={value} onChange={(e) => setValue(e.target.value)} />
      <Button type="submit" variant="secondary" disabled={!/^\d+$/.test(value.trim())} loading={action.isPending}>
        Save
      </Button>
    </form>
  );
}

function AdminActions({ booking }: { booking: BookingDetail }) {
  const action = useBookingAction(booking.id);
  const pay = useRecordLaunchPayout(booking.id);
  const toast = useToast();
  const [reason, setReason] = useState("");
  const [kind, setKind] = useState<PayoutKind>(booking.base_paid_paise ? "bonus" : "base");
  const due = kind === "base" ? booking.base_paise : booking.bonus_paise;
  const [amount, setAmount] = useState(paiseToRupeesInput(due));
  const [reference, setReference] = useState("");
  const [metrics, setMetrics] = useState({
    views: booking.metrics.views?.toString() ?? "",
    reach: booking.metrics.reach?.toString() ?? "",
    shares: booking.metrics.shares?.toString() ?? "",
  });
  const ok = (msg: string) => ({ onSuccess: () => toast.success(msg), onError: (e: unknown) => toast.error(errorMessage(e)) });
  const canPayBase = ["verified", "completed"].includes(booking.status) && !booking.base_paid_paise;
  const canPayBonus = booking.bonus_status === "earned" && !booking.bonus_paid_paise;
  const num = (v: string) => (v.trim() ? Number(v.replace(/,/g, "")) : null);
  const cancellable = ["accepted", "submitted", "changes_requested", "approved", "published"].includes(booking.status);
  const metricsWaiting = !!booking.metrics.submitted_at && !booking.metrics.confirmed_at;
  const disputeOpen = !!booking.dispute && !booking.dispute.resolved_at;
  const nothingToDo =
    !booking.flag_reasons.length &&
    booking.status !== "published" &&
    !metricsWaiting &&
    booking.bonus_status !== "held" &&
    !canPayBase &&
    !canPayBonus &&
    !disputeOpen &&
    !cancellable;

  return (
    <Card>
      <CardHeader
        title="NextBanyan team"
        description={booking.is_design ? "Pay the designer and settle problems." : "Verify posts, confirm numbers, pay pages and settle problems."}
      />
      <div className="flex flex-col gap-5">
        {nothingToDo && <p className="text-sm text-muted">Nothing waiting on the NextBanyan team for this booking.</p>}
        {booking.flag_reasons.length > 0 && (
          <Alert tone="warn" title="Flags">
            {booking.flag_reasons.map((f) => FLAG_TEXT[f] ?? f).join(" · ")}
          </Alert>
        )}
        {booking.status === "published" && (
          <div>
            <p className="mb-2 text-sm">
              Open the post, check it's live, matches the approved draft and is labelled as an ad.
              {booking.post_url && (
                <a href={booking.post_url} target="_blank" rel="noreferrer noopener" className="ml-1 font-semibold text-forest underline">
                  Open post
                </a>
              )}
            </p>
            <Button loading={action.isPending && action.variables?.action === "verify"} onClick={() => action.mutate({ action: "verify" }, ok("Post verified. Base fee due within 48 hours."))}>
              Verify delivery
            </Button>
          </div>
        )}
        {booking.metrics.submitted_at && !booking.metrics.confirmed_at && (
          <form
            className="grid grid-cols-3 gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              action.mutate({ action: "metrics/confirm", views: num(metrics.views), reach: num(metrics.reach), shares: num(metrics.shares) }, ok("Insights confirmed."));
            }}
          >
            <TextField label="Views" inputMode="numeric" value={metrics.views} onChange={(e) => setMetrics({ ...metrics, views: e.target.value })} />
            <TextField label="Reach" inputMode="numeric" value={metrics.reach} onChange={(e) => setMetrics({ ...metrics, reach: e.target.value })} />
            <TextField label="Shares" inputMode="numeric" value={metrics.shares} onChange={(e) => setMetrics({ ...metrics, shares: e.target.value })} />
            <Button
              type="submit"
              variant="secondary"
              className="col-span-3 justify-self-start"
              loading={action.isPending && action.variables?.action === "metrics/confirm"}
            >
              Confirm insights
            </Button>
            {booking.metrics.has_screenshot && (
              <a href={bookingInsightsUrl(booking.id)} target="_blank" rel="noreferrer" className="col-span-3 text-sm font-semibold text-forest underline">
                Open the insights screenshot
              </a>
            )}
          </form>
        )}
        {booking.bonus_status === "held" && (
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => action.mutate({ action: "bonus", earned: true }, ok("Bonus approved."))} loading={action.isPending && action.variables?.action === "bonus"}>
              Clicks look genuine: pay bonus
            </Button>
            <Button variant="danger" onClick={() => action.mutate({ action: "bonus", earned: false, note: "Clicks didn't look genuine" }, ok("Bonus refused."))}>
              Refuse bonus
            </Button>
          </div>
        )}
        {(canPayBase || canPayBonus) && (
          <form
            className="grid gap-3 sm:grid-cols-2 sm:items-end"
            onSubmit={(e) => {
              e.preventDefault();
              const paise = rupeesToPaise(amount);
              if (!paise || !reference.trim()) return;
              pay.mutate({ kind, amount_paise: paise, reference: reference.trim() }, { ...ok(`Payment recorded. The ${booking.is_design ? "designer" : "page"} is asked to confirm it.`), onSettled: () => setReference("") });
            }}
          >
            <SelectField
              label="Pay"
              value={kind}
              onChange={(e) => {
                const k = e.target.value as PayoutKind;
                setKind(k);
                setAmount(paiseToRupeesInput(k === "base" ? booking.base_paise : booking.bonus_paise));
              }}
            >
              {canPayBase && <option value="base">{booking.is_design ? "Design fee" : "Base fee"}</option>}
              {canPayBonus && <option value="bonus">Bonus</option>}
            </SelectField>
            <TextField label="Amount" prefix="₹" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} hint={`Owed ${formatINR(due)}`} />
            <TextField label="UPI / bank reference" className="sm:col-span-2" value={reference} onChange={(e) => setReference(e.target.value)} />
            <Button type="submit" loading={pay.isPending} className="justify-self-start">
              Record payment
            </Button>
          </form>
        )}
        {booking.dispute && !booking.dispute.resolved_at && (
          <ResolveDispute booking={booking} />
        )}
        {["accepted", "submitted", "changes_requested", "approved", "published"].includes(booking.status) && (
          <div className="flex flex-wrap items-end gap-2 border-t border-line pt-4">
            <TextField label="Cancel this booking (no payment; the slot is offered again)" className="min-w-64 flex-1" placeholder="Reason, e.g. no draft after 3 reminders" value={reason} onChange={(e) => setReason(e.target.value)} />
            <Button variant="danger" disabled={!reason.trim()} onClick={() => action.mutate({ action: "cancel", reason: reason.trim() }, ok("Booking cancelled."))}>
              Cancel booking
            </Button>
          </div>
        )}
      </div>
    </Card>
  );
}

function ResolveDispute({ booking }: { booking: BookingDetail }) {
  const action = useBookingAction(booking.id);
  const toast = useToast();
  const [resolution, setResolution] = useState("");
  const [cancel, setCancel] = useState(false);
  return (
    <form
      className="flex flex-col gap-2 rounded-2xl bg-coral-soft/60 p-3"
      onSubmit={(e) => {
        e.preventDefault();
        action.mutate(
          { action: "dispute/resolve", resolution: resolution.trim(), cancel_booking: cancel },
          { onSuccess: () => toast.success("Dispute resolved."), onError: (err) => toast.error(errorMessage(err)) },
        );
      }}
    >
      <p className="text-sm font-bold">Open dispute: {booking.dispute?.reason}</p>
      <TextAreaField label="Resolution (both sides see it)" value={resolution} onChange={(e) => setResolution(e.target.value)} />
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" className="h-4 w-4 accent-forest" checked={cancel} onChange={(e) => setCancel(e.target.checked)} />
        Also cancel the booking
      </label>
      <Button type="submit" disabled={!resolution.trim()} loading={action.isPending} className="self-start">
        Resolve
      </Button>
    </form>
  );
}

function RaiseDispute({ booking }: { booking: BookingDetail }) {
  const action = useBookingAction(booking.id);
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  if (booking.dispute && !booking.dispute.resolved_at) {
    return <Alert tone="warn" title="Dispute open">The NextBanyan team is looking into it: “{booking.dispute.reason}”</Alert>;
  }
  if (["offered", "declined", "expired", "withdrawn"].includes(booking.status)) return null;
  return open ? (
    <form
      className="flex flex-col gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        action.mutate({ action: "dispute", reason: reason.trim() }, { onSuccess: () => toast.success("The NextBanyan team has been told."), onError: (err) => toast.error(errorMessage(err)) });
      }}
    >
      <TextAreaField label="What went wrong?" value={reason} onChange={(e) => setReason(e.target.value)} />
      <div className="flex gap-2">
        <Button type="submit" variant="danger" disabled={!reason.trim()} loading={action.isPending}>
          Raise dispute
        </Button>
        <Button variant="ghost" onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
    </form>
  ) : (
    <Button variant="ghost" size="sm" onClick={() => setOpen(true)}>
      Report a problem with this booking
    </Button>
  );
}

export default function LaunchBookingPage() {
  const { id = "" } = useParams();
  const me = useMe();
  const isAdmin = me.data?.user.role === "admin";
  const base = useLaunchBase();
  const booking = useBooking(id);
  const [undoing, setUndoing] = useState<RecordedPayment | null>(null);

  return (
    <QueryState query={booking}>
      {(b) => {
        const latest = b.submissions[b.submissions.length - 1];
        const canReview = b.status === "submitted";
        return (
          <>
            <Link to={`${base}/${b.campaign.id}`} className="mb-3 inline-block text-sm font-semibold text-forest hover:underline">
              ← {b.campaign.title}
            </Link>
            <PageHeader
              eyebrow={`${accountTypeLabel(b.account_type)} · ${b.wave.name}`}
              title={<TeamLink to={`/admin/verification/${b.page.id}`}>@{b.page.handle}</TeamLink>}
              description={
                b.is_design
                  ? `${b.page.display_name} · ${formatINR(b.base_paise)} for one design`
                  : `${b.page.display_name} · ${formatNumber(b.page.follower_count)} followers · ${formatINR(b.base_paise)} base${b.bonus_paise ? ` + ${formatINR(b.bonus_paise)} bonus` : ""}`
              }
              action={
                <>
                  <StatusBadge status={BOOKING_TONE[b.status] ?? b.status} label={bookingStatus(b, "brand")} />
                  {isAdmin && (
                    <OpenCreatorButton profileId={b.page.id} then={`/app/offers/${b.id}`}>
                      {b.awaiting === "page" ? "Answer" : "Open"} as @{b.page.handle}
                    </OpenCreatorButton>
                  )}
                </>
              }
            />
            {b.next_step && (
              <div className="mb-5">
                <Alert tone={b.awaiting === (isAdmin ? "double" : "brand") ? "warn" : "info"} title={b.awaiting === (isAdmin ? "double" : "brand") ? "Your turn" : "Next"}>
                  {b.next_step}
                </Alert>
              </div>
            )}
            <div className="grid gap-5 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
              <div className="flex flex-col gap-5">
                {isAdmin && <AdminActions booking={b} />}
                <Card>
                  <CardHeader
                    title={b.is_design ? "Design" : "Draft"}
                    description={
                      b.is_design
                        ? "Once you approve it, the pages in this wave can post it and the designer's fee is due."
                        : "Pages make original content; you approve it before it goes live."
                    }
                  />
                  {latest ? (
                    <>
                      <DraftView submission={latest} isDesign={b.is_design} />
                      {canReview && <ReviewDraft booking={b} />}
                      {b.submissions.length > 1 && (
                        <details className="mt-4">
                          <summary className="cursor-pointer text-sm font-semibold text-forest">{b.is_design ? "Earlier versions" : "Earlier drafts"}</summary>
                          <div className="mt-3 flex flex-col gap-3">
                            {b.submissions.slice(0, -1).reverse().map((s) => (
                              <DraftView key={s.id} submission={s} compact isDesign={b.is_design} />
                            ))}
                          </div>
                        </details>
                      )}
                    </>
                  ) : (
                    <p className="text-sm text-muted">{b.is_design ? "No design yet." : "No draft yet."}</p>
                  )}
                </Card>
                {!b.is_design && (
                  <Card>
                    <CardHeader title="Post and results" />
                    <div className="flex flex-col gap-4 text-sm">
                      {b.post_url ? (
                        <p>
                          Posted {formatDateTime(b.published_at)} ·{" "}
                          <a href={b.post_url} target="_blank" rel="noreferrer noopener" className="font-semibold text-forest underline">
                            open the post
                          </a>
                          {b.delivery_verified_at && <Badge tone="green" className="ml-2">Verified</Badge>}
                        </p>
                      ) : (
                        <p className="text-muted">Not posted yet.</p>
                      )}
                      {b.tracking_url && (
                        <div className="flex flex-wrap items-center gap-2">
                          <code className="min-w-0 truncate rounded-lg bg-cream px-2 py-1 text-xs">{b.tracking_url}</code>
                          <CopyButton text={b.tracking_url} label="Copy" />
                          <span className="text-muted">{formatNumber(b.valid_clicks)} valid clicks</span>
                        </div>
                      )}
                      <MetricsLine booking={b} />
                      {b.campaign.bonus_metric === "conversions" && ["published", "verified", "completed"].includes(b.status) && !isAdmin && (
                        <ConversionsForm booking={b} />
                      )}
                      {b.bonus_status && (
                        <p>
                          Bonus: <span className="font-semibold">{{ pending: "results still coming in", earned: "earned", missed: "not reached", held: "held for a check" }[b.bonus_status]}</span>
                          {b.campaign.bonus_condition ? ` (${b.campaign.bonus_condition})` : ""}
                        </p>
                      )}
                    </div>
                  </Card>
                )}
              </div>
              <div className="flex flex-col gap-5">
                <Card>
                  <CardHeader title={b.is_design ? "Payments to the designer" : "Payments to the page"} />
                  <PaymentsList
                    payouts={b.payouts}
                    isDesign={b.is_design}
                    onUndo={
                      isAdmin
                        ? (p) => setUndoing({ kind: "page", id: p.id, what: `${formatINR(p.amount_paise)} to @${b.page.handle}` })
                        : undefined
                    }
                  />
                  {undoing && <UndoPaymentDialog payment={undoing} onClose={() => setUndoing(null)} />}
                  {b.payout_due_at && !b.base_paid_paise && <p className="mt-2 text-sm text-muted">{b.is_design ? "Design fee" : "Base fee"} due by {formatDateTime(b.payout_due_at)}.</p>}
                </Card>
                <Card>
                  <CardHeader title="History" />
                  <Timeline entries={b.timeline} />
                </Card>
                {!isAdmin && <RaiseDispute booking={b} />}
              </div>
            </div>
          </>
        );
      }}
    </QueryState>
  );
}
