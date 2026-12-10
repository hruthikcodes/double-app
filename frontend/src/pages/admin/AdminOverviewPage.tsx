import { Link } from "react-router";

import { ShieldIcon, StoreIcon } from "@/components/icons";
import { Card, PageHeader } from "@/components/ui";
import { useAdminInfluencers } from "@/features/admin/api";

export default function AdminOverviewPage() {
  const queue = useAdminInfluencers({ status: "pending", submitted: true, page: 1 });
  const waiting = queue.data?.total;
  return (
    <>
      <PageHeader title="Double admin" description="Keep the marketplace trustworthy: verify creators, review flags, run managed campaigns." />
      <div className="grid gap-4 sm:grid-cols-2">
        <Link to="/admin/verification" className="block">
          <Card className="h-full transition-colors hover:bg-mint/40">
            <ShieldIcon size={28} className="text-forest" />
            <p className="mt-3 text-lg font-bold">Verification queue</p>
            <p className="text-muted">{waiting == null ? "Loading…" : `${waiting} influencer${waiting === 1 ? "" : "s"} waiting`}</p>
          </Card>
        </Link>
        <Link to="/admin/businesses" className="block">
          <Card className="h-full transition-colors hover:bg-mint/40">
            <StoreIcon size={28} className="text-forest" />
            <p className="mt-3 text-lg font-bold">Businesses</p>
            <p className="text-muted">Plans, suspensions and managed set-ups</p>
          </Card>
        </Link>
      </div>
    </>
  );
}
