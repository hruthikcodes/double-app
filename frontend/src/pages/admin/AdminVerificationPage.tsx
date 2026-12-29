import clsx from "clsx";
import { useState } from "react";
import { Link } from "react-router";

import { Card, EmptyState, inputClasses, PageHeader, Pager, QueryState, StatusBadge } from "@/components/ui";
import { useAdminInfluencers } from "@/features/admin/api";
import { formatDateTime, formatNumber } from "@/lib/format";
import { accountTypeLabel, type VerificationStatus } from "@/lib/types";

const TABS: { value: VerificationStatus | ""; label: string }[] = [
  { value: "pending", label: "Waiting" },
  { value: "verified", label: "Verified" },
  { value: "rejected", label: "Rejected" },
  { value: "", label: "All" },
];

export default function AdminVerificationPage() {
  const [status, setStatus] = useState<VerificationStatus | "">("pending");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const query = useAdminInfluencers({ status, q: q || undefined, submitted: status === "pending", page });

  return (
    <>
      <PageHeader title="Creator verification" description="Check each insights screenshot against the audience numbers, and each meme designer's portfolio." />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div role="tablist" aria-label="Status" className="flex flex-wrap gap-1 rounded-full bg-paper p-1 ring-1 ring-line">
          {TABS.map((t) => (
            <button
              key={t.label}
              role="tab"
              aria-selected={status === t.value}
              className={clsx(
                "rounded-full px-3.5 py-1.5 text-sm font-semibold",
                status === t.value ? "bg-ink text-cream" : "text-ink hover:bg-mint/60",
              )}
              onClick={() => {
                setStatus(t.value);
                setPage(1);
              }}
            >
              {t.label}
            </button>
          ))}
        </div>
        <input
          type="search"
          className={clsx(inputClasses, "max-w-xs")}
          placeholder="Search handle or email"
          aria-label="Search influencers"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setPage(1);
          }}
        />
      </div>
      <QueryState query={query}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState title={status === "pending" ? "Queue is empty" : "No influencers found"} />
          ) : (
            <>
              <Card className="p-0">
                <ul className="divide-y divide-line">
                  {data.items.map((i) => (
                    <li key={i.id}>
                      <Link to={`/admin/verification/${i.id}`} className="flex flex-wrap items-center gap-3 px-5 py-4 hover:bg-cream">
                        <div className="min-w-0 flex-1">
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
                        <div className="text-right text-sm">
                          <StatusBadge status={i.verification_status} />
                          <p className="mt-1 text-xs text-muted">
                            {i.submitted_at ? `Submitted ${formatDateTime(i.submitted_at)}` : "Not submitted"}
                          </p>
                        </div>
                      </Link>
                    </li>
                  ))}
                </ul>
              </Card>
              <Pager page={page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
    </>
  );
}
