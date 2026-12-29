import { useState } from "react";

import {
  Alert,
  ButtonLink,
  Card,
  CardHeader,
  ConfirmDialog,
  CopyButton,
  EmptyState,
  PageHeader,
  Pager,
  QueryState,
  Stat,
  StatusBadge,
  useToast,
} from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { LaunchEarningsCard } from "@/features/launch/LaunchEarningsCard";
import { useInfluencerReport } from "@/features/reports/api";
import { conversion } from "@/features/reports/MetricTiles";
import { useConfirmPayout, usePayouts } from "@/features/settlements/api";
import { PayoutList } from "@/features/settlements/PayoutList";
import { errorMessage } from "@/lib/api";
import { formatBps, formatINR, formatNumber } from "@/lib/format";
import type { InfluencerReport, Payout } from "@/lib/types";

function Balances({ report }: { report: InfluencerReport }) {
  if (report.businesses.length === 0) {
    return <p className="text-sm text-muted">Commission appears here once bills from your offers are verified.</p>;
  }
  return (
    <ul className="-mx-5 divide-y divide-line sm:-mx-6">
      {report.businesses.map((b) => (
        <li key={b.business_id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 sm:px-6">
          <div>
            <p className="font-bold">{b.business_name}</p>
            <p className="text-sm text-muted">
              Earned {formatINR(b.earned_paise)} · paid {formatINR(b.paid_paise)}
            </p>
          </div>
          <p className="text-right">
            <span className="block text-xs text-muted">Still to be paid</span>
            <span className={b.outstanding_paise > 0 ? "font-extrabold" : "font-bold text-muted"}>{formatINR(b.outstanding_paise)}</span>
          </p>
        </li>
      ))}
    </ul>
  );
}

function DealResults({ report }: { report: InfluencerReport }) {
  if (report.deals.length === 0) {
    return <EmptyState title="No deals yet" description="Accepted deals and their results show up here." />;
  }
  return (
    <ul className="flex flex-col gap-3">
      {report.deals.map((d) => (
        <li key={d.deal_id} className="rounded-2xl bg-cream px-4 py-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="font-bold">{d.business_name}</p>
              <p className="text-sm text-muted">
                {d.campaign_title} · {formatBps(d.commission_bps)} commission
              </p>
            </div>
            <StatusBadge status={d.status} />
          </div>
          <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-2 text-sm sm:grid-cols-4">
            <div>
              <dt className="text-xs text-muted">Codes issued</dt>
              <dd className="font-semibold">{formatNumber(d.metrics.codes_issued)}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Verified bills</dt>
              <dd className="font-semibold">
                {formatNumber(d.metrics.verified_bills)}
                {d.metrics.pending > 0 && <span className="font-normal text-muted"> (+{d.metrics.pending} pending)</span>}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Sales</dt>
              <dd className="font-semibold">{formatINR(d.metrics.sales_paise)}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">Commission</dt>
              <dd className="font-semibold">{formatINR(d.metrics.commission_paise)}</dd>
            </div>
          </dl>
          {d.offer_url && d.status === "accepted" && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <code className="min-w-0 truncate rounded-lg bg-paper px-2 py-1 text-xs">{d.offer_url}</code>
              <CopyButton text={d.offer_url} label="Copy link for bio" />
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}

export default function EarningsPage() {
  const report = useInfluencerReport();
  const isDesigner = useMe().data?.influencer?.account_type === "designer";
  const [page, setPage] = useState(1);
  const payouts = usePayouts({ page });
  const confirm = useConfirmPayout();
  const toast = useToast();
  const [confirming, setConfirming] = useState<Payout | null>(null);

  return (
    <QueryState query={report}>
      {(r) => (
        <>
          <PageHeader
            eyebrow="Earnings"
            title="Your earnings"
            description={
              isDesigner
                ? "NextBanyan pays your fee for each design a brand approves."
                : "Launch Campaign fees are paid by NextBanyan. Local Promotion commission is paid by each business directly."
            }
            action={
              <ButtonLink to={`/i/${r.handle}`} variant="secondary" size="sm">
                View public profile
              </ButtonLink>
            }
          />
          <div className="flex flex-col gap-5">
            <LaunchEarningsCard />
            {isDesigner && r.deals.length === 0 ? null : (
              <>
                <Card>
                  <CardHeader title="Local Promotions" description="Commission on verified bills, paid to you directly by each business." />
                  <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
                    <Stat label="Commission earned" value={formatINR(r.earned_paise)} hint="On verified bills" />
                    <Stat label="Paid to you" value={formatINR(r.paid_paise)} />
                    <Stat label="Still to be paid" value={formatINR(r.outstanding_paise)} />
                    <Stat
                      label="Verified bills"
                      value={formatNumber(r.totals.verified_bills)}
                      hint={`${conversion(r.totals)} of ${formatNumber(r.totals.codes_issued)} codes`}
                    />
                  </dl>
                  {r.unconfirmed_payouts > 0 && (
                    <div className="mt-4">
                      <Alert tone="info" title="Confirm the payments you've received">
                        Confirming tells the business the money reached you and keeps both sides' balances in step.
                      </Alert>
                    </div>
                  )}
                </Card>
                <Card>
                  <CardHeader title="Payments" description="Recorded by businesses. Confirm each one once it reaches you." />
                  <QueryState query={payouts}>
                    {(data) =>
                      data.items.length === 0 ? (
                        <p className="text-sm text-muted">No payments recorded yet.</p>
                      ) : (
                      <>
                          <PayoutList payouts={data.items} perspective="influencer" onConfirm={setConfirming} />
                          <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
                      </>
                      )
                    }
                  </QueryState>
                </Card>
                <Card>
                  <CardHeader title="By business" />
                  <Balances report={r} />
                </Card>
                <Card>
                  <CardHeader title="Your deals" description="Codes, verified bills and commission per offer." />
                  {Object.keys(r.deals_by_status).length > 0 && (
                    <ul className="mb-4 flex flex-wrap gap-2" aria-label="Deals by status">
                      {Object.entries(r.deals_by_status).map(([status, n]) => (
                        <li key={status}>
                          <StatusBadge status={status} label={`${n} ${status}`} />
                        </li>
                      ))}
                    </ul>
                  )}
                  <DealResults report={r} />
                </Card>
              </>
            )}
          </div>
          <ConfirmDialog
            open={confirming != null}
            title="Confirm you received this payment?"
            confirmLabel="Yes, I received it"
            loading={confirm.isPending}
            onCancel={() => setConfirming(null)}
            onConfirm={() =>
              confirming &&
              confirm.mutate(confirming.id, {
                onSuccess: () => toast.success("Payment confirmed. The business has been told."),
                onError: (err) => toast.error(errorMessage(err)),
                onSettled: () => setConfirming(null),
              })
            }
          >
            {confirming &&
              `${formatINR(confirming.amount_paise)} from ${confirming.business_name}, reference ${confirming.reference}. Only confirm once the money has reached you.`}
          </ConfirmDialog>
        </>
      )}
    </QueryState>
  );
}
