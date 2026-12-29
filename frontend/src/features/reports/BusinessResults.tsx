import { lazy, Suspense } from "react";
import { Link } from "react-router";

import { Badge, Card, CardHeader, EmptyState, QueryState, Spinner, StatusBadge, buttonClasses } from "@/components/ui";
import type { BusinessReport, InfluencerReportRow } from "@/lib/types";

import { redemptionsCsvUrl, useBusinessReport, type ReportScope } from "./api";
import { BusinessMetricTiles } from "./MetricTiles";
import { MetricsTable } from "./MetricsTable";

const DailyChart = lazy(() => import("./DailyChart"));

/** Cheapest cost per verified bill first; influencers without verified bills last. */
export function byCostPerBill(a: InfluencerReportRow, b: InfluencerReportRow): number {
  const ca = a.metrics.cost_per_bill_paise ?? Number.POSITIVE_INFINITY;
  const cb = b.metrics.cost_per_bill_paise ?? Number.POSITIVE_INFINITY;
  return ca - cb || b.metrics.verified_bills - a.metrics.verified_bills || a.handle.localeCompare(b.handle);
}

export function CsvLink({ scope, label = "Export CSV" }: { scope: ReportScope; label?: string }) {
  return (
    <a href={redemptionsCsvUrl(scope)} download className={buttonClasses("secondary", "sm")}>
      {label}
    </a>
  );
}

export function InfluencerComparison({ report }: { report: BusinessReport }) {
  const rows = [...report.influencers].sort(byCostPerBill);
  if (rows.length === 0) {
    return (
      <EmptyState
        title="No influencer results yet"
        description="Once customers redeem codes, each influencer's verified bills, sales and cost per bill appear here."
      />
    );
  }
  return (
    <>
      <MetricsTable
        caption="Influencers compared by cost per verified bill"
        nameHeader="Influencer"
        rows={rows.map((r) => ({
          id: r.influencer_id,
          title: `@${r.handle}`,
          subtitle: r.display_name,
          highlight: r.worth_booking_again,
          badge: r.worth_booking_again ? <Badge tone="lime">Worth booking again</Badge> : undefined,
          metrics: r.metrics,
        }))}
      />
      <p className="mt-3 text-xs text-muted">
        Cost per bill = (commission + NextBanyan fee) ÷ verified bills. “Worth booking again” marks the lowest cost per
        bill among influencers with at least 3 verified bills.
      </p>
    </>
  );
}

/** Everything a business owner sees about results, for all campaigns or one. */
export function BusinessResults({ scope, campaignLink }: { scope: ReportScope; campaignLink?: (id: string) => string }) {
  const report = useBusinessReport(scope);
  return (
    <QueryState query={report}>
      {(r) => (
        <div className="flex flex-col gap-5">
          <Card>
            <CardHeader
              title="Results"
              description={
                scope.campaignId
                  ? "Only verified bills count toward sales, commission and NextBanyan's fee."
                  : `${r.active_campaigns} active ${r.active_campaigns === 1 ? "campaign" : "campaigns"}. Only verified bills count toward sales, commission and NextBanyan's fee.`
              }
              action={<CsvLink scope={scope} />}
            />
            <BusinessMetricTiles m={r.totals} />
          </Card>
          <Card>
            <CardHeader title="Verified bills per day" />
            <Suspense fallback={<Spinner label="Loading chart" />}>
              <DailyChart data={r.daily} />
            </Suspense>
          </Card>
          <Card>
            <CardHeader title="Influencers compared" description="Who brings verified bills at the lowest cost." />
            <InfluencerComparison report={r} />
          </Card>
          {campaignLink && r.campaigns.length > 0 && (
            <Card>
              <CardHeader title="Campaigns" />
              <MetricsTable
                caption="Results per campaign"
                nameHeader="Campaign"
                rows={r.campaigns.map((c) => ({
                  id: c.campaign_id,
                  title: (
                    <Link to={campaignLink(c.campaign_id)} className="hover:underline">
                      {c.title}
                    </Link>
                  ),
                  badge: <StatusBadge status={c.status} />,
                  subtitle: c.is_managed ? "Managed by NextBanyan" : undefined,
                  metrics: c.metrics,
                }))}
              />
            </Card>
          )}
        </div>
      )}
    </QueryState>
  );
}
