import { ButtonLink, CardList, EmptyState, PageHeader, Pager, QueryState, SearchField, Tabs } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { useDeals } from "@/features/deals/api";
import { DealRow } from "@/features/deals/DealRow";
import type { DealStatus } from "@/lib/types";
import { useListParams } from "@/lib/useListParams";

type Side = "business" | "influencer" | "admin";

/** The first tab is where they start. */
const TABS: Record<Side, { value: DealStatus | "all"; label: string }[]> = {
  influencer: [
    { value: "proposed", label: "New proposals" },
    { value: "countered", label: "Your counter-offers" },
    { value: "accepted", label: "Live" },
    { value: "all", label: "All" },
  ],
  business: [
    { value: "countered", label: "Counter-offers" },
    { value: "proposed", label: "Sent" },
    { value: "accepted", label: "Live" },
    { value: "all", label: "All" },
  ],
  admin: [
    { value: "all", label: "All" },
    { value: "proposed", label: "Sent" },
    { value: "countered", label: "Counter-offers" },
    { value: "accepted", label: "Live" },
    { value: "declined", label: "Declined" },
    { value: "withdrawn", label: "Withdrawn" },
    { value: "ended", label: "Ended" },
  ],
};
const DESCRIPTION: Record<Side, string> = {
  influencer: "Proposals from local businesses. Accept, decline or suggest different terms.",
  business: "Every proposal you've sent and each influencer's reply.",
  admin: "Every proposal between a business and a creator.",
};

export default function DealsPage() {
  const role = useMe().data?.user.role;
  const side: Side = role === "influencer" || role === "admin" ? role : "business";
  const { get, set, page, setPage } = useListParams();
  const q = get("q");
  const status = (get("status") || TABS[side][0].value) as DealStatus | "all";
  const deals = useDeals({ status: status === "all" ? "" : status, q, page });

  return (
    <>
      <PageHeader title="Deals" description={DESCRIPTION[side]} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs label="Deal status" tabs={TABS[side]} value={status} onChange={(value) => set({ status: value })} />
        {side === "admin" && (
          <SearchField label="Search deals" placeholder="Business, campaign or @creator" value={q} onChange={(value) => set({ q: value })} />
        )}
      </div>
      <QueryState query={deals}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={q ? "No deals found" : "Nothing here yet"}
              description={
                side === "influencer"
                  ? "When a business invites you, the proposal shows up here and in your notifications."
                  : "Open a campaign and use Find influencers to send proposals."
              }
              action={side !== "influencer" && <ButtonLink to={side === "admin" ? "/admin/campaigns" : "/app/campaigns"}>Go to campaigns</ButtonLink>}
            />
          ) : (
            <>
              <CardList>
                {data.items.map((d) => (
                  <DealRow key={d.id} deal={d} perspective={side} />
                ))}
              </CardList>
              <Pager page={page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
    </>
  );
}
