import { useState } from "react";
import { Link, useParams } from "react-router";

import {
  BackLink,
  buttonClasses,
  CardList,
  EmptyState,
  PageHeader,
  Pager,
  QueryState,
  StatusBadge,
  Tabs,
} from "@/components/ui";
import { OpenAccountButton } from "@/features/accounts/OpenAccountButton";
import { ActivityCard } from "@/features/activity/ActivityList";
import { useAdminInfluencer, useCreatorEarnings } from "@/features/admin/api";
import { CreatorChecks } from "@/features/admin/CreatorChecks";
import { useDeals } from "@/features/deals/api";
import { DealRow } from "@/features/deals/DealRow";
import { useBookings } from "@/features/launch/api";
import { BookingRow } from "@/features/launch/BookingRow";
import { LaunchEarningsCard } from "@/features/launch/LaunchEarningsCard";
import { LocalEarnings } from "@/features/reports/LocalEarnings";
import { useListParams } from "@/lib/useListParams";

const TABS = [
  { value: "", label: "Checks" },
  { value: "work", label: "Work" },
  { value: "earnings", label: "Earnings" },
  { value: "activity", label: "Activity" },
];

function Work({ creatorId }: { creatorId: string }) {
  const [page, setPage] = useState(1);
  const [bookingPage, setBookingPage] = useState(1);
  const deals = useDeals({ influencer_id: creatorId, page });
  const bookings = useBookings({ influencer_id: creatorId, page: bookingPage });
  return (
    <div className="flex flex-col gap-5">
      <section>
        <h2 className="mb-2 text-lg font-bold">Deals with local businesses</h2>
        <QueryState query={deals}>
          {(data) =>
            data.items.length === 0 ? (
              <EmptyState title="No deals yet" />
            ) : (
              <>
                <CardList>
                  {data.items.map((d) => (
                    <DealRow key={d.id} deal={d} perspective="admin" />
                  ))}
                </CardList>
                <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
              </>
            )
          }
        </QueryState>
      </section>
      <section>
        <h2 className="mb-2 text-lg font-bold">Bookings in Launch Campaigns</h2>
        <QueryState query={bookings}>
          {(data) =>
            data.items.length === 0 ? (
              <EmptyState title="No bookings yet" />
            ) : (
              <>
                <CardList>
                  {data.items.map((b) => (
                    <BookingRow key={b.id} booking={b} />
                  ))}
                </CardList>
                <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setBookingPage} />
              </>
            )
          }
        </QueryState>
      </section>
    </div>
  );
}

function Earnings({ creatorId, isDesigner }: { creatorId: string; isDesigner: boolean }) {
  const earnings = useCreatorEarnings(creatorId);
  return (
    <QueryState query={earnings}>
      {(e) => (
        <div className="flex flex-col gap-5">
          <LaunchEarningsCard earnings={e.launch} isDesigner={isDesigner} forTeam />
          {(!isDesigner || e.local.deals.length > 0) && <LocalEarnings report={e.local} forTeam />}
        </div>
      )}
    </QueryState>
  );
}

export default function AdminInfluencerPage() {
  const { id = "" } = useParams();
  const query = useAdminInfluencer(id);
  const { get, replace } = useListParams();
  const tab = get("tab");

  return (
    <>
      <BackLink to="/admin/verification">Creators</BackLink>
      <QueryState query={query}>
        {(p) => (
          <>
            <PageHeader
              title={
                <>
                  {p.display_name} <StatusBadge status={p.verification_status} />
                </>
              }
              description={
                <>
                  @{p.handle} ·{" "}
                  <Link to={`/admin/users/${p.user_id}`} className="font-semibold text-forest hover:underline">
                    {p.user_full_name}
                  </Link>{" "}
                  · {p.user_email}
                </>
              }
              action={
                <>
                  <Link to={`/i/${p.handle}`} className={buttonClasses("secondary")}>
                    Public page
                  </Link>
                  <OpenAccountButton userId={p.user_id} name={p.user_full_name} />
                </>
              }
            />
            <div className="mb-5">
              <Tabs label="About this creator" tabs={TABS} value={tab} onChange={(value) => replace({ tab: value })} />
            </div>
            {tab === "work" ? (
              <Work creatorId={p.id} />
            ) : tab === "earnings" ? (
              <Earnings creatorId={p.id} isDesigner={p.account_type === "designer"} />
            ) : tab === "activity" ? (
              <ActivityCard filters={{ creator_id: p.id }} description="Everything about their page, deals, bookings, bills and payments." />
            ) : (
              <CreatorChecks key={p.id} creator={p} />
            )}
          </>
        )}
      </QueryState>
    </>
  );
}
