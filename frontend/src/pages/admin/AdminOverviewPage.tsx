import { Link } from "react-router";

import { FlagIcon, MegaphoneIcon, ShieldIcon, StoreIcon } from "@/components/icons";
import { Button, Card, CardHeader, PageHeader, useToast } from "@/components/ui";
import { useAdminInfluencers } from "@/features/admin/api";
import { useAdminRedemptions, useRunVerification } from "@/features/redeem/api";
import { errorMessage } from "@/lib/api";

function Tile({ to, icon, title, text }: { to: string; icon: React.ReactNode; title: string; text: string }) {
  return (
    <Link to={to} className="block">
      <Card className="h-full transition-colors hover:bg-mint/40">
        <span className="text-forest">{icon}</span>
        <p className="mt-3 text-lg font-bold">{title}</p>
        <p className="text-muted">{text}</p>
      </Card>
    </Link>
  );
}

const count = (n: number | undefined, one: string, many: string) =>
  n == null ? "Loading…" : `${n} ${n === 1 ? one : many}`;

export default function AdminOverviewPage() {
  const queue = useAdminInfluencers({ status: "pending", submitted: true, page: 1 });
  const flags = useAdminRedemptions({ status: "flagged", page: 1 });
  const verify = useRunVerification();
  const toast = useToast();
  return (
    <>
      <PageHeader title="Double admin" description="Keep the marketplace trustworthy: verify creators, review flags, run managed campaigns." />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Tile to="/admin/verification" icon={<ShieldIcon size={28} />} title="Verification queue" text={count(queue.data?.total, "influencer waiting", "influencers waiting")} />
        <Tile to="/admin/flags" icon={<FlagIcon size={28} />} title="Flagged bills" text={count(flags.data?.total, "bill to review", "bills to review")} />
        <Tile to="/admin/businesses" icon={<StoreIcon size={28} />} title="Businesses" text="Plans, suspensions and managed set-ups" />
        <Tile to="/admin/campaigns" icon={<MegaphoneIcon size={28} />} title="Campaigns" text="All campaigns, including managed ones" />
      </div>
      <Card className="mt-5">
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
                  onSuccess: (r) => toast.success(`Verified ${r.verified} bill(s); expired ${r.expired_codes} code(s).`),
                  onError: (err) => toast.error(errorMessage(err)),
                })
              }
            >
              Run now
            </Button>
          }
        />
      </Card>
    </>
  );
}
