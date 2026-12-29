import { Link } from "react-router";

import { CardList, EmptyState, PageHeader, Pager, QueryState, SearchField, StatusBadge, Tabs } from "@/components/ui";
import { useAdminInfluencers } from "@/features/admin/api";
import { formatDateTime, formatNumber } from "@/lib/format";
import { accountTypeLabel, type VerificationStatus } from "@/lib/types";
import { useListParams } from "@/lib/useListParams";

type Show = VerificationStatus | "all";
const TABS: { value: Show; label: string }[] = [
  { value: "pending", label: "Waiting" },
  { value: "verified", label: "Verified" },
  { value: "rejected", label: "Rejected" },
  { value: "all", label: "All" },
];

export default function AdminVerificationPage() {
  const { get, set, page, setPage } = useListParams();
  const q = get("q");
  const show = (get("status") || "pending") as Show;
  const query = useAdminInfluencers({ status: show === "all" ? "" : show, q, submitted: show === "pending", page });

  return (
    <>
      <PageHeader
        title="Creators"
        description="Check each new page's screenshot against its numbers, and each meme designer's portfolio. Open anyone to see their work and earnings."
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs label="Status" tabs={TABS} value={show} onChange={(value) => set({ status: value })} />
        <SearchField label="Search creators" placeholder="@page, name or email" value={q} onChange={(value) => set({ q: value })} />
      </div>
      <QueryState query={query}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState title={show === "pending" && !q ? "Nobody is waiting" : "No creators found"} />
          ) : (
            <>
              <CardList>
                {data.items.map((i) => (
                  <li key={i.id}>
                    <Link to={`/admin/verification/${i.id}`} className="flex flex-wrap items-center gap-3 px-5 py-4 hover:bg-cream">
                      <div className="min-w-0 flex-1 basis-56 break-words">
                        <p className="font-bold">
                          {i.display_name} <span className="font-normal text-muted">@{i.handle}</span>
                        </p>
                        <p className="text-sm text-muted">
                          {accountTypeLabel(i.account_type)} ·{" "}
                          {i.account_type !== "designer" && `${formatNumber(i.follower_count)} followers · `}
                          {i.niches.join(", ")} ·{" "}
                          {i.user_email}
                          {i.ownership_verified ? " · owner confirmed" : ""}
                        </p>
                      </div>
                      <div className="text-sm sm:text-right">
                        <StatusBadge status={i.verification_status} />
                        <p className="mt-1 text-xs text-muted">
                          {i.submitted_at ? `Submitted ${formatDateTime(i.submitted_at)}` : "Not submitted"}
                        </p>
                      </div>
                    </Link>
                  </li>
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
