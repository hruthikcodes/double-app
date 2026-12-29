import { ButtonLink, CardList, EmptyState, PageHeader, Pager, QueryState, SearchField, Tabs } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { useCampaignBase, useCampaigns } from "@/features/campaigns/api";
import { CampaignRow } from "@/features/campaigns/CampaignRow";
import type { CampaignStatus } from "@/lib/types";
import { useListParams } from "@/lib/useListParams";

const TABS: { value: CampaignStatus | ""; label: string }[] = [
  { value: "", label: "All" },
  { value: "active", label: "Active" },
  { value: "draft", label: "Drafts" },
  { value: "paused", label: "Paused" },
  { value: "completed", label: "Completed" },
  { value: "cancelled", label: "Cancelled" },
];

export default function CampaignsPage() {
  const isAdmin = useMe().data?.user.role === "admin";
  const base = useCampaignBase();
  const { get, set, page, setPage } = useListParams();
  const q = get("q");
  const status = get("status") as CampaignStatus | "";
  const managed = get("managed") === "yes" || undefined;
  const query = useCampaigns({ status, q, managed, page });

  return (
    <>
      <PageHeader
        title="Campaigns"
        description={
          isAdmin
            ? "Every campaign on NextBanyan. Managed ones are run by the NextBanyan team."
            : "Each campaign is one offer. Invite influencers to share it."
        }
        action={<ButtonLink to={`${base}/new`}>{isAdmin ? "New managed campaign" : "New campaign"}</ButtonLink>}
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs label="Status" tabs={TABS} value={status} onChange={(value) => set({ status: value })} />
        {isAdmin && (
          <>
            <SearchField label="Search campaigns" placeholder="Campaign or business" value={q} onChange={(value) => set({ q: value })} />
            <label className="flex items-center gap-2 text-sm font-semibold">
              <input
                type="checkbox"
                className="h-4 w-4 accent-forest"
                checked={!!managed}
                onChange={(e) => set({ managed: e.target.checked ? "yes" : "" })}
              />
              Managed only
            </label>
          </>
        )}
      </div>
      <QueryState query={query}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={status || q || managed ? "No campaigns here" : "No campaigns yet"}
              description="Create a campaign, then find influencers whose followers live near you."
              action={<ButtonLink to={`${base}/new`}>Create a campaign</ButtonLink>}
            />
          ) : (
            <>
              <CardList>
                {data.items.map((c) => (
                  <CampaignRow key={c.id} campaign={c} base={base} showBusiness={isAdmin} />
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
