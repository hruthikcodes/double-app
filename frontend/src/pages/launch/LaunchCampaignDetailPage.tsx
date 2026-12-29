import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import {
  Alert,
  Badge,
  Button,
  ButtonLink,
  Card,
  CardHeader,
  CheckboxField,
  ConfirmDialog,
  Dialog,
  PageHeader,
  QueryState,
  SelectField,
  Stat,
  StatusBadge,
  TextField,
  useToast,
} from "@/components/ui";
import { TeamLink } from "@/features/admin/TeamLink";
import { useMe } from "@/features/auth/api";
import { useCreateInvoice, useLaunchInvoices } from "@/features/invoices/api";
import {
  BOOKING_TONE,
  bookingStatus,
  INDUSTRY_LABEL,
  LAUNCH_STATUS_TEXT,
  useAddLine,
  useBookingAction,
  useCampaignBookings,
  useFillLine,
  useLaunchAction,
  useLaunchBase,
  useLaunchCampaign,
  useLaunchReport,
  useLedger,
  useRecordLedger,
  useUpdateLine,
} from "@/features/launch/api";
import { LaunchResults } from "@/features/launch/LaunchResults";
import { PlanSummary } from "@/features/launch/PlanSummary";
import { type RecordedPayment, UndoPaymentDialog } from "@/features/money/UndoPaymentDialog";
import { PayAdvance } from "@/features/payments/PayAdvance";
import { errorMessage } from "@/lib/api";
import { formatBps, formatDate, formatDateTime, formatINR, formatNumber, paiseToRupeesInput, rupeesToPaise } from "@/lib/format";
import { bonusForBase, planSize } from "@/lib/launchFees";
import { ACCOUNT_TYPES, LANGUAGES, type AccountType, type Booking, type LaunchCampaign, type LaunchLine } from "@/lib/types";

const DECLARATIONS = [
  "We own or are licensed to use the promotional material (posters, trailers, music, logos) pages will use.",
  "Pages won't be asked to fake public reactions, reviews or testimonials, or to make claims we can't back up.",
  "Every post and Story will be labelled as an ad (#ad, Sponsored or Paid partnership), as ASCI guidelines require.",
];

function LaunchDialog({ campaign, onClose }: { campaign: LaunchCampaign; onClose: () => void }) {
  const action = useLaunchAction(campaign.id);
  const toast = useToast();
  const [ticked, setTicked] = useState<boolean[]>(DECLARATIONS.map(() => false));
  const over = campaign.plan.total_paise > campaign.budget_paise;
  return (
    <Dialog
      open
      onClose={onClose}
      title="Launch and send offers?"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Not yet
          </Button>
          <Button
            disabled={!ticked.every(Boolean) || over}
            loading={action.isPending}
            onClick={() =>
              action.mutate("launch", {
                onSuccess: (c) => {
                  toast.success(`Live. ${c.counts.offered} offers sent to the best-matching pages.`);
                  onClose();
                },
                onError: (err) => toast.error(errorMessage(err)),
              })
            }
          >
            Launch
          </Button>
        </>
      }
    >
      <p className="mb-3">
        NextBanyan sends fixed offers to the best-matching pages for each line. Each page has {campaign.offer_expiry_hours} hours to reply; if
        one declines or doesn't answer, the next best page gets the offer.
      </p>
      {over && <Alert tone="error">The plan's cap is above the budget. Edit the draft first.</Alert>}
      <div className="mt-3 flex flex-col gap-3 text-ink">
        {DECLARATIONS.map((text, i) => (
          <CheckboxField
            key={text}
            label={text}
            checked={ticked[i]}
            onChange={(e) => setTicked((prev) => prev.map((v, j) => (j === i ? e.target.checked : v)))}
          />
        ))}
      </div>
    </Dialog>
  );
}

function LineRow({ campaign, line }: { campaign: LaunchCampaign; line: LaunchLine }) {
  const base = useLaunchBase();
  const fill = useFillLine(campaign.id);
  const update = useUpdateLine(campaign.id);
  const toast = useToast();
  const [more, setMore] = useState(false);
  const [pages, setPages] = useState(String(line.pages_needed));
  const running = campaign.status === "active";
  const isDesign = line.account_type === "designer";
  const kind = line.label.toLowerCase();
  const pct = line.pages_needed ? Math.round((line.committed / line.pages_needed) * 100) : 0;
  return (
    <li className="rounded-2xl bg-cream px-4 py-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-bold">
            {formatNumber(line.pages_needed)}{" "}
            {isDesign
              ? `${line.pages_needed === 1 ? "design" : "designs"} by meme designers`
              : line.pages_needed === 1
                ? kind.replace(/s$/, "").replace(" pages", " page")
                : kind}
          </p>
          <p className="text-sm text-muted">
            {isDesign
              ? `${formatINR(line.base_paise)} per approved design`
              : `${formatINR(line.base_paise)} base${line.bonus_paise ? ` + ${formatINR(line.bonus_paise)} bonus` : ""} per page`}
          </p>
        </div>
        <p className="text-right text-sm">
          <span className="font-bold">{formatNumber(line.committed)}</span> booked · {formatNumber(line.offered)} waiting ·{" "}
          {formatNumber(line.open_slots)} open
        </p>
      </div>
      <div className="mt-2 h-2 overflow-hidden rounded-full bg-paper" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label={isDesign ? "Designers booked" : "Pages booked"}>
        <div className="h-full rounded-full bg-forest" style={{ width: `${pct}%` }} />
      </div>
      {running && (
        <div className="mt-3 flex flex-wrap gap-2">
          <ButtonLink to={`${base}/${campaign.id}/lines/${line.id}/find`} size="sm" variant="secondary">
            {isDesign ? "Find designers" : "Find pages"}
          </ButtonLink>
          {line.open_slots > 0 && (
            <Button
              size="sm"
              variant="secondary"
              loading={fill.isPending}
              onClick={() =>
                fill.mutate(line.id, {
                  onSuccess: (r) =>
                    toast.success(r.invited ? `${r.invited} more offers sent.` : `No more matching ${isDesign ? "designers" : "pages"} right now. Try again as more join.`),
                  onError: (e) => toast.error(errorMessage(e)),
                })
              }
            >
              Fill open slots
            </Button>
          )}
          <Button size="sm" variant="ghost" onClick={() => setMore((m) => !m)}>
            {more ? "Close" : isDesign ? "More designs" : "More pages"}
          </Button>
        </div>
      )}
      {more && (
        <form
          className="mt-3 flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            update.mutate(
              { lineId: line.id, pages_needed: Number(pages) },
              {
                onSuccess: () => {
                  toast.success("Line updated.");
                  setMore(false);
                },
                onError: (err) => toast.error(errorMessage(err)),
              },
            );
          }}
        >
          <TextField label={isDesign ? "Designs on this line" : "Pages on this line"} inputMode="numeric" className="w-40" value={pages} onChange={(e) => setPages(e.target.value)} />
          <Button type="submit" size="sm" loading={update.isPending}>
            Save
          </Button>
        </form>
      )}
    </li>
  );
}

function AddLineForm({ campaign, waveId, onDone }: { campaign: LaunchCampaign; waveId: string; onDone: () => void }) {
  const add = useAddLine(campaign.id);
  const toast = useToast();
  const [type, setType] = useState<AccountType>("meme_page");
  const [pages, setPages] = useState("5");
  const [basePrice, setBasePrice] = useState("3500");
  const [bonus, setBonus] = useState(campaign.bonus_metric === "none" ? "0" : "500");
  const isDesign = type === "designer";
  const noBonus = campaign.bonus_metric === "none" || isDesign;
  return (
    <form
      className="mt-3 grid gap-3 rounded-2xl border border-dashed border-line p-3 sm:grid-cols-[1.4fr_0.6fr_0.8fr_0.8fr_auto] sm:items-end"
      onSubmit={(e) => {
        e.preventDefault();
        add.mutate(
          {
            wave_id: waveId,
            account_type: type,
            pages_needed: Number(pages),
            base_paise: rupeesToPaise(basePrice) ?? 0,
            bonus_paise: noBonus ? 0 : rupeesToPaise(bonus) ?? 0,
          },
          {
            onSuccess: () => {
              toast.success(isDesign ? "Designs added." : "Pages added.");
              onDone();
            },
            onError: (err) => toast.error(errorMessage(err)),
          },
        );
      }}
    >
      <SelectField
        label="Pages or designers"
        value={type}
        onChange={(e) => {
          const next = e.target.value as AccountType;
          if ((next === "designer") !== isDesign) {
            // Designs cost far less than posts, so start again from a sensible price.
            setBasePrice(next === "designer" ? "500" : "3500");
            setPages(next === "designer" ? "2" : "5");
          }
          setType(next);
        }}
      >
        {ACCOUNT_TYPES.map((a) => (
          <option key={a.value} value={a.value}>
            {a.label}
          </option>
        ))}
      </SelectField>
      <TextField label={isDesign ? "Designs" : "How many"} inputMode="numeric" value={pages} onChange={(e) => setPages(e.target.value)} />
      <TextField
        label={isDesign ? "Fee each" : "Base"}
        prefix="₹"
        inputMode="decimal"
        value={basePrice}
        onChange={(e) => {
          setBasePrice(e.target.value);
          const p = rupeesToPaise(e.target.value);
          if (p && campaign.bonus_metric !== "none") setBonus(paiseToRupeesInput(bonusForBase(p)));
        }}
      />
      <TextField label="Bonus" prefix="₹" inputMode="decimal" disabled={noBonus} value={noBonus ? "0" : bonus} onChange={(e) => setBonus(e.target.value)} />
      <Button type="submit" loading={add.isPending}>
        Add
      </Button>
    </form>
  );
}

function WavesCard({ campaign }: { campaign: LaunchCampaign }) {
  const [adding, setAdding] = useState<string | null>(null);
  const open = campaign.status === "active" || campaign.status === "draft";
  return (
    <Card>
      <CardHeader title="Waves and pages" description={campaign.status === "draft" ? "Nothing is sent until you launch." : undefined} />
      <div className="flex flex-col gap-5">
        {campaign.waves.map((w) => (
          <section key={w.id} aria-label={w.name}>
            <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="font-bold">{w.name}</h3>
              <p className="text-sm text-muted">
                Post {formatDate(w.publish_from)}
                {formatDate(w.publish_from) !== formatDate(w.publish_until) ? ` – ${formatDate(w.publish_until)}` : ""}
              </p>
            </div>
            <ul className="flex flex-col gap-2">
              {campaign.lines
                .filter((l) => l.wave_id === w.id)
                .sort((a, b) => b.pages_needed - a.pages_needed || a.label.localeCompare(b.label))
                .map((l) => (
                  <LineRow key={l.id} campaign={campaign} line={l} />
                ))}
            </ul>
            {open && campaign.status === "active" && (
              <>
                {adding === w.id ? (
                  <AddLineForm campaign={campaign} waveId={w.id} onDone={() => setAdding(null)} />
                ) : (
                  <Button variant="ghost" size="sm" className="mt-2" onClick={() => setAdding(w.id)}>
                    + Add pages or designers
                  </Button>
                )}
              </>
            )}
          </section>
        ))}
      </div>
    </Card>
  );
}

function BookingRow({ booking }: { booking: Booking }) {
  const base = useLaunchBase();
  const action = useBookingAction(booking.id);
  const toast = useToast();
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-3">
      <div className="min-w-0">
        <Link to={`${base}/bookings/${booking.id}`} className="font-bold text-forest hover:underline">
          @{booking.page.handle}
        </Link>{" "}
        <span className="text-sm text-muted">
          {ACCOUNT_TYPES.find((a) => a.value === booking.account_type)?.label} · {booking.wave.name}
        </span>
        <p className="text-xs text-muted">
          {[
            booking.next_step ?? (booking.status === "offered" && `Offer expires ${formatDateTime(booking.offer_expires_at)}`),
            booking.valid_clicks > 0 && `${formatNumber(booking.valid_clicks)} valid clicks`,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>
      <div className="flex items-center gap-2">
        <StatusBadge status={BOOKING_TONE[booking.status] ?? booking.status} label={bookingStatus(booking, "brand")} />
        {booking.status === "submitted" && (
          <ButtonLink to={`${base}/bookings/${booking.id}`} size="sm">
            {booking.is_design ? "Review design" : "Review draft"}
          </ButtonLink>
        )}
        {booking.status === "offered" && (
          <Button
            size="sm"
            variant="ghost"
            loading={action.isPending}
            onClick={() =>
              action.mutate({ action: "withdraw" }, { onSuccess: () => toast.success("Offer withdrawn."), onError: (e) => toast.error(errorMessage(e)) })
            }
          >
            Withdraw
          </Button>
        )}
      </div>
    </li>
  );
}

function BookingsCard({ campaignId }: { campaignId: string }) {
  const bookings = useCampaignBookings(campaignId);
  const [showClosed, setShowClosed] = useState(false);
  return (
    <Card>
      <CardHeader title="Pages and designers" description="Every offer and booking, newest first." />
      <QueryState query={bookings}>
        {(rows) => {
          const closed = new Set(["declined", "expired", "withdrawn"]);
          const visible = rows.filter((b) => showClosed || !closed.has(b.status)).reverse();
          return rows.length === 0 ? (
            <p className="text-sm text-muted">No offers yet. If no page matched, the NextBanyan team can onboard more; then use Fill open slots.</p>
          ) : (
            <>
              <ul className="-my-3 divide-y divide-line">
                {visible.map((b) => (
                  <BookingRow key={b.id} booking={b} />
                ))}
              </ul>
              {rows.some((b) => closed.has(b.status)) && (
                <Button variant="ghost" size="sm" className="mt-3" onClick={() => setShowClosed((s) => !s)}>
                  {showClosed ? "Hide declined and expired" : "Show declined and expired"}
                </Button>
              )}
            </>
          );
        }}
      </QueryState>
    </Card>
  );
}

function InvoicesSection({ campaign, isAdmin }: { campaign: LaunchCampaign; isAdmin: boolean }) {
  const invoices = useLaunchInvoices(campaign.id, isAdmin);
  const create = useCreateInvoice();
  const navigate = useNavigate();
  const toast = useToast();
  const waiting = campaign.spend.uninvoiced_paise;
  const items = invoices.data?.items ?? [];
  if (items.length === 0 && waiting === 0) return null;
  return (
    <section className="mt-5" aria-label="Invoices">
      <h3 className="font-bold">Invoices</h3>
      {items.length > 0 && (
        <ul className="divide-y divide-line text-sm">
          {items.map((inv) => (
            <li key={inv.id}>
              <Link
                to={`${isAdmin ? "/admin" : "/app"}/invoices/${inv.id}`}
                className="flex flex-wrap items-center justify-between gap-3 py-2 hover:underline"
              >
                <span className="font-semibold text-forest">{inv.status === "draft" ? "Draft invoice" : inv.number}</span>
                <span className="flex items-center gap-3">
                  <span className="font-bold tabular-nums">{formatINR(inv.total_paise)}</span>
                  <StatusBadge status={inv.status} />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {waiting > 0 && (
        <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-muted">
            {formatINR(waiting)} of finished work isn't on an invoice yet{campaign.tax_bps > 0 ? ` (before ${formatBps(campaign.tax_bps)} tax)` : ""}.
          </p>
          {isAdmin && (
            <Button
              size="sm"
              variant="secondary"
              loading={create.isPending}
              onClick={() =>
                create.mutate(
                  { launch_campaign_id: campaign.id },
                  { onSuccess: (inv) => navigate(`/admin/invoices/${inv.id}`), onError: (e) => toast.error(errorMessage(e)) },
                )
              }
            >
              Create invoice
            </Button>
          )}
        </div>
      )}
    </section>
  );
}

function MoneyCard({ campaign, isAdmin }: { campaign: LaunchCampaign; isAdmin: boolean }) {
  const ledger = useLedger(campaign.id);
  const record = useRecordLedger(campaign.id);
  const toast = useToast();
  const [kind, setKind] = useState<"funding" | "refund">("funding");
  const [amount, setAmount] = useState("");
  const [reference, setReference] = useState("");
  const [undoing, setUndoing] = useState<RecordedPayment | null>(null);
  const s = campaign.spend;
  return (
    <Card>
      <CardHeader
        title="Money"
        description={`${isAdmin ? "The brand pays" : "You pay"} NextBanyan for the campaign; NextBanyan pays the pages and designers within 48 hours of finished work and returns what isn't used.`}
      />
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <Stat
          label="Owed for finished work"
          value={formatINR(s.earned_total_paise + s.tax_paise)}
          hint={`${formatINR(s.earned_creator_paise)} ${campaign.plan.designs ? "pages and designers" : "pages"} + ${formatINR(s.earned_fee_paise)} fee${s.tax_paise ? ` + ${formatINR(s.tax_paise)} tax` : ""}`}
        />
        <Stat label="Paid to NextBanyan" value={formatINR(s.funded_paise)} hint={s.refunded_paise ? `after ${formatINR(s.refunded_paise)} refunded` : undefined} />
        <Stat label={s.balance_paise >= 0 ? "Unused balance" : "Still to pay"} value={formatINR(Math.abs(s.balance_paise))} />
        <Stat label="Most still payable" value={formatINR(s.committed_creator_paise)} hint="To pages that said yes" />
        <Stat label="Paid out to pages" value={formatINR(s.paid_out_paise)} />
      </dl>
      <QueryState query={ledger}>
        {(entries) =>
          entries.length > 0 ? (
            <ul className="mt-4 divide-y divide-line text-sm">
              {entries.map((e) => (
                <li key={e.id} className="flex items-center justify-between gap-3 py-2">
                  <span className="min-w-0 flex-1 break-words">
                    {e.kind === "funding" ? "Payment received" : "Refund sent"} · {e.reference}
                    <span className="block text-xs text-muted">{formatDateTime(e.received_at)}</span>
                  </span>
                  <span className="font-bold tabular-nums">{formatINR(e.amount_paise)}</span>
                  {isAdmin && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() =>
                        setUndoing({
                          kind: e.kind === "funding" ? "received" : "returned",
                          id: e.id,
                          what: `${formatINR(e.amount_paise)} ${e.kind === "funding" ? "from" : "back to"} ${campaign.business_name}`,
                        })
                      }
                    >
                      Undo
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-4 text-sm text-muted">No payments recorded yet.</p>
          )
        }
      </QueryState>
      {!isAdmin && campaign.payable_online_paise > 0 && <PayAdvance campaign={campaign} />}
      <InvoicesSection campaign={campaign} isAdmin={isAdmin} />
      {isAdmin && (
        <form
          className="mt-4 grid gap-3 sm:grid-cols-[0.9fr_0.8fr_1.2fr_auto] sm:items-end"
          onSubmit={(e) => {
            e.preventDefault();
            const paise = rupeesToPaise(amount);
            if (!paise || !reference.trim()) return;
            record.mutate(
              { kind, amount_paise: paise, reference: reference.trim() },
              {
                onSuccess: () => {
                  toast.success(kind === "funding" ? "Payment recorded." : "Refund recorded.");
                  setAmount("");
                  setReference("");
                },
                onError: (err) => toast.error(errorMessage(err)),
              },
            );
          }}
        >
          <SelectField label="Record" value={kind} onChange={(e) => setKind(e.target.value as "funding" | "refund")}>
            <option value="funding">Payment from the brand</option>
            <option value="refund">Refund to the brand</option>
          </SelectField>
          <TextField label="Amount" prefix="₹" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
          <TextField label="Reference" placeholder="NEFT / UPI reference" value={reference} onChange={(e) => setReference(e.target.value)} />
          <Button type="submit" loading={record.isPending}>
            Save
          </Button>
        </form>
      )}
      {undoing && <UndoPaymentDialog payment={undoing} onClose={() => setUndoing(null)} />}
    </Card>
  );
}

function Facts({ c }: { c: LaunchCampaign }) {
  const where = [...c.target_states, ...c.target_cities.map((x) => x.name)].join(", ") || "All of India";
  return (
    <dl className="grid gap-3 text-sm sm:grid-cols-2">
      <div>
        <dt className="text-muted">Audience</dt>
        <dd className="font-semibold">
          {where} · {c.target_age_brackets.join(", ") || "any age"}
        </dd>
      </div>
      <div>
        <dt className="text-muted">Languages</dt>
        <dd className="font-semibold">{c.languages.map((l) => LANGUAGES.find((x) => x.value === l)?.label ?? l).join(", ") || "Any"}</dd>
      </div>
      <div>
        <dt className="text-muted">Bonus</dt>
        <dd className="font-semibold">{c.bonus_condition ?? "No bonus: fixed fee only"}</dd>
      </div>
      <div>
        <dt className="text-muted">Tracking links open</dt>
        <dd className="truncate font-semibold">
          {c.destination_url ? (
            <a href={c.destination_url} target="_blank" rel="noreferrer noopener" className="text-forest underline">
              {c.destination_url}
            </a>
          ) : (
            "—"
          )}
        </dd>
      </div>
      <div className="sm:col-span-2">
        <dt className="text-muted">What to make</dt>
        <dd className="whitespace-pre-line">{c.brief}</dd>
      </div>
      <div className="sm:col-span-2">
        <dt className="text-muted">Deliverables</dt>
        <dd>{c.deliverables}</dd>
      </div>
    </dl>
  );
}

export default function LaunchCampaignDetailPage() {
  const { id = "" } = useParams();
  const me = useMe();
  const isAdmin = me.data?.user.role === "admin";
  const base = useLaunchBase();
  const campaign = useLaunchCampaign(id);
  const report = useLaunchReport(id, campaign.data != null && campaign.data.status !== "draft");
  const action = useLaunchAction(id);
  const toast = useToast();
  const [launching, setLaunching] = useState(false);
  const [confirm, setConfirm] = useState<"complete" | "cancel" | null>(null);

  return (
    <QueryState query={campaign}>
      {(c) => (
        <>
          <Link to={base} className="mb-3 inline-block text-sm font-semibold text-forest hover:underline">
            ← Launch campaigns
          </Link>
          <PageHeader
            eyebrow={
              <span className="flex flex-wrap items-center gap-2">
                <TeamLink to={`/admin/businesses/${c.business_id}`}>{c.business_name}</TeamLink> · {INDUSTRY_LABEL[c.industry]}
                {c.is_managed && <Badge tone="dark">Managed by NextBanyan</Badge>}
              </span>
            }
            title={c.title}
            description={`${formatDate(c.starts_at)} – ${formatDate(c.ends_at)} · ${planSize(c.plan)} planned`}
            action={
              <>
                <StatusBadge status={c.status} label={LAUNCH_STATUS_TEXT[c.status]} />
                {c.status === "draft" && (
                  <>
                    <ButtonLink to={`${base}/${c.id}/edit`} variant="secondary">
                      Edit
                    </ButtonLink>
                    <Button onClick={() => setLaunching(true)}>Launch</Button>
                  </>
                )}
                {c.status === "active" && (
                  <Button variant="secondary" onClick={() => setConfirm("complete")}>
                    Complete
                  </Button>
                )}
                {(c.status === "active" || c.status === "draft") && (
                  <Button variant="ghost" onClick={() => setConfirm("cancel")}>
                    Cancel campaign
                  </Button>
                )}
              </>
            }
          />
          {c.status === "draft" && (
            <div className="mb-5">
              <Alert tone="info" title="This is a draft">
                Check the plan, then launch. Offers go out straight away, best-matching pages first.
              </Alert>
            </div>
          )}
          <div className="grid gap-5 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
            <div className="flex flex-col gap-5">
              <WavesCard campaign={c} />
              {c.status !== "draft" && <BookingsCard campaignId={c.id} />}
            </div>
            <div className="flex flex-col gap-5">
              <Card>
                <CardHeader title="Plan" />
                <PlanSummary plan={c.plan} feeBps={c.fee_bps} budgetPaise={c.budget_paise} taxBps={c.tax_bps} />
              </Card>
              <Card>
                <CardHeader title="Brief" />
                <Facts c={c} />
              </Card>
            </div>
          </div>
          {c.status !== "draft" && (
            <div className="mt-5 flex flex-col gap-5">
              {report.data && <LaunchResults report={report.data} canSaveGroup={!isAdmin} />}
              <MoneyCard campaign={c} isAdmin={isAdmin} />
            </div>
          )}
          {launching && <LaunchDialog campaign={c} onClose={() => setLaunching(false)} />}
          <ConfirmDialog
            open={confirm != null}
            title={confirm === "complete" ? "Complete this campaign?" : "Cancel this campaign?"}
            confirmLabel={confirm === "complete" ? "Complete" : "Cancel campaign"}
            danger={confirm === "cancel"}
            loading={action.isPending}
            onCancel={() => setConfirm(null)}
            onConfirm={() =>
              confirm &&
              action.mutate(confirm, {
                onSuccess: () => toast.success(confirm === "complete" ? "Campaign completed." : "Campaign cancelled."),
                onError: (err) => toast.error(errorMessage(err)),
                onSettled: () => setConfirm(null),
              })
            }
          >
            {confirm === "complete"
              ? "Open offers are withdrawn. Pages with work in progress must finish or be cancelled first."
              : "Open offers are withdrawn and pages that haven't posted yet are released without payment. Posts already live are still paid."}
          </ConfirmDialog>
        </>
      )}
    </QueryState>
  );
}
