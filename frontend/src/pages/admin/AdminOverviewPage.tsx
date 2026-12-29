import type { ReactNode } from "react";
import { Link } from "react-router";

import { FlagIcon, InboxIcon, InvoiceIcon, QueueIcon, ShieldIcon, WalletIcon } from "@/components/icons";
import { Alert, ButtonLink, Card, CardHeader, PageHeader, QueryState, Stat } from "@/components/ui";
import { ActivityList } from "@/features/activity/ActivityList";
import { useActivity } from "@/features/activity/api";
import { useAdminOverview } from "@/features/reports/api";
import { formatINR, formatNumber, formatPeriod } from "@/lib/format";

function Tile({ to, icon, title, n, one, many }: { to: string; icon: ReactNode; title: string; n: number; one: string; many: string }) {
  return (
    <Link to={to} className="block">
      <Card className="h-full transition-colors hover:bg-mint/40">
        <span className="flex items-center justify-between text-forest">
          {icon}
          {n > 0 && <span className="rounded-full bg-coral-soft px-2 py-0.5 text-xs font-bold text-danger">To do</span>}
        </span>
        <p className="mt-3 text-lg font-bold">{title}</p>
        <p className="text-muted">
          {formatNumber(n)} {n === 1 ? one : many}
        </p>
      </Card>
    </Link>
  );
}

function LatestActivity() {
  const activity = useActivity({}, 1, 8);
  return (
    <Card>
      <CardHeader
        title="Latest activity"
        action={
          <ButtonLink to="/admin/activity" variant="secondary" size="sm">
            See everything
          </ButtonLink>
        }
      />
      <QueryState query={activity}>
        {(data) =>
          data.items.length === 0 ? <p className="text-sm text-muted">Nothing recorded yet.</p> : <ActivityList entries={data.items} />
        }
      </QueryState>
    </Card>
  );
}

export default function AdminOverviewPage() {
  const overview = useAdminOverview();
  return (
    <>
      <PageHeader title="Overview" description="What needs you now, and how NextBanyan is doing." />
      <QueryState query={overview}>
        {(o) => (
          <div className="flex flex-col gap-5">
            {o.problems.length > 0 && (
              <Alert tone="warn" title="The server needs attention">
                {o.problems.map((problem) => (
                  <p key={problem}>{problem}</p>
                ))}
                <Link to="/admin/system" className="font-semibold underline">
                  Open System
                </Link>
              </Alert>
            )}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <Tile
                to="/admin/launch-queue"
                icon={<QueueIcon size={28} />}
                title="Launch queue"
                n={o.launch_actions}
                one="thing to do"
                many="things to do"
              />
              <Tile
                to="/admin/verification"
                icon={<ShieldIcon size={28} />}
                title="Creators to check"
                n={o.influencers_waiting}
                one="creator waiting"
                many="creators waiting"
              />
              <Tile
                to="/admin/bills?status=flagged"
                icon={<FlagIcon size={28} />}
                title="Bills to review"
                n={o.flagged_redemptions}
                one="bill looks odd"
                many="bills look odd"
              />
              <Tile to="/admin/leads" icon={<InboxIcon size={28} />} title="Enquiries" n={o.new_leads} one="new enquiry" many="new enquiries" />
              <Tile
                to="/admin/invoices?status=draft"
                icon={<InvoiceIcon size={28} />}
                title="Invoices"
                n={o.draft_invoices}
                one="draft to issue"
                many="drafts to issue"
              />
              <Tile
                to="/admin/money?view=online&show=refunds"
                icon={<WalletIcon size={28} />}
                title="Refunds"
                n={o.refunds_due}
                one="refund to send"
                many="refunds to send"
              />
            </div>
            <Card>
              <CardHeader
                title="In total"
                description="Money counts verified bills only."
                action={
                  <ButtonLink to="/admin/insights" variant="secondary" size="sm">
                    See insights
                  </ButtonLink>
                }
              />
              <dl className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">
                <Stat label="Businesses" value={formatNumber(o.businesses)} hint={`${formatNumber(o.active_businesses)} active`} />
                <Stat label="Creators" value={formatNumber(o.influencers)} hint={`${formatNumber(o.verified_influencers)} verified`} />
                <Stat label="Local campaigns" value={formatNumber(o.active_campaigns)} hint="Running now" />
                <Stat label="Launch Campaigns" value={formatNumber(o.active_launch_campaigns)} hint="Running now" />
                <Stat label="Verified bills" value={formatNumber(o.verified_bills)} />
                <Stat label="Sales through creators" value={formatINR(o.gmv_paise)} hint="On verified bills" />
                <Stat label="Our fees on bills" value={formatINR(o.double_revenue_month_paise)} hint={formatPeriod(o.month)} />
              </dl>
            </Card>
            <LatestActivity />
          </div>
        )}
      </QueryState>
    </>
  );
}
