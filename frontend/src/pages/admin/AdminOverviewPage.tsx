import { Link } from "react-router";

import { FlagIcon, InboxIcon, MegaphoneIcon, QueueIcon, ReceiptIcon, SettingsIcon, ShieldIcon, StoreIcon, ListIcon } from "@/components/icons";
import { Button, Card, CardHeader, PageHeader, QueryState, Stat, useToast } from "@/components/ui";
import { useAdminOverview } from "@/features/reports/api";
import { useRunVerification } from "@/features/redeem/api";
import { errorMessage } from "@/lib/api";
import { formatINR, formatNumber, formatPeriod } from "@/lib/format";

function Tile({ to, icon, title, text, urgent }: { to: string; icon: React.ReactNode; title: string; text: string; urgent?: boolean }) {
  return (
    <Link to={to} className="block">
      <Card className="h-full transition-colors hover:bg-mint/40">
        <span className="flex items-center justify-between text-forest">
          {icon}
          {urgent && <span className="rounded-full bg-coral-soft px-2 py-0.5 text-xs font-bold text-danger">Needs attention</span>}
        </span>
        <p className="mt-3 text-lg font-bold">{title}</p>
        <p className="text-muted">{text}</p>
      </Card>
    </Link>
  );
}

const count = (n: number, one: string, many: string) => `${formatNumber(n)} ${n === 1 ? one : many}`;

export default function AdminOverviewPage() {
  const overview = useAdminOverview();
  const verify = useRunVerification();
  const toast = useToast();
  return (
    <>
      <PageHeader title="NextBanyan admin" description="Keep the marketplace trustworthy: verify creators, review flags, run managed campaigns and invoice fees." />
      <QueryState query={overview}>
        {(o) => (
          <div className="flex flex-col gap-5">
            <Card>
              <CardHeader title="Platform totals" description="Money counts verified bills only." />
              <dl className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
                <Stat label="Businesses" value={formatNumber(o.businesses)} hint={`${formatNumber(o.active_businesses)} active`} />
                <Stat label="Influencers" value={formatNumber(o.influencers)} hint={`${formatNumber(o.verified_influencers)} verified`} />
                <Stat label="Active campaigns" value={formatNumber(o.active_campaigns)} />
                <Stat label="Verified bills" value={formatNumber(o.verified_bills)} />
                <Stat label="GMV" value={formatINR(o.gmv_paise)} hint="Sales on verified bills" />
                <Stat label="NextBanyan revenue" value={formatINR(o.double_revenue_month_paise)} hint={formatPeriod(o.month)} />
              </dl>
            </Card>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Tile
                to="/admin/launch-queue"
                icon={<QueueIcon size={28} />}
                title="Launch queue"
                text={`${count(o.launch_actions, "thing", "things")} to do · ${count(o.active_launch_campaigns, "campaign", "campaigns")} live`}
                urgent={o.launch_actions > 0}
              />
              <Tile
                to="/admin/verification"
                icon={<ShieldIcon size={28} />}
                title="Verification queue"
                text={count(o.influencers_waiting, "influencer waiting", "influencers waiting")}
                urgent={o.influencers_waiting > 0}
              />
              <Tile
                to="/admin/flags"
                icon={<FlagIcon size={28} />}
                title="Flagged bills"
                text={count(o.flagged_redemptions, "bill to review", "bills to review")}
                urgent={o.flagged_redemptions > 0}
              />
              <Tile to="/admin/leads" icon={<InboxIcon size={28} />} title="Leads" text={count(o.new_leads, "new enquiry", "new enquiries")} urgent={o.new_leads > 0} />
              <Tile to="/admin/invoices" icon={<ReceiptIcon size={28} />} title="Invoices" text={count(o.draft_invoices, "draft to issue", "drafts to issue")} />
              <Tile to="/admin/businesses" icon={<StoreIcon size={28} />} title="Businesses" text="Plans, suspensions and managed set-ups" />
              <Tile to="/admin/campaigns" icon={<MegaphoneIcon size={28} />} title="Campaigns" text="All campaigns, including managed ones" />
              <Tile to="/admin/settings" icon={<SettingsIcon size={28} />} title="Settings" text="Fee per bill, cap and defaults" />
              <Tile to="/admin/audit" icon={<ListIcon size={28} />} title="Audit log" text="Every change to money and trust" />
            </div>
            <Card>
              <CardHeader
                title="Verification job"
                description="Runs every hour: verifies bills whose refund window has passed and expires old codes."
                action={
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={verify.isPending}
                    onClick={() =>
                      verify.mutate(undefined, {
                        onSuccess: (r) => {
                          toast.success(`Verified ${r.verified} bill(s); expired ${r.expired_codes} code(s).`);
                          void overview.refetch();
                        },
                        onError: (err) => toast.error(errorMessage(err)),
                      })
                    }
                  >
                    Run now
                  </Button>
                }
              />
            </Card>
          </div>
        )}
      </QueryState>
    </>
  );
}
