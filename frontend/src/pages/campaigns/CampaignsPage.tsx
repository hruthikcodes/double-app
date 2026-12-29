import clsx from "clsx";
import { useState } from "react";
import { Link } from "react-router";

import { Badge, ButtonLink, Card, EmptyState, inputClasses, PageHeader, Pager, QueryState, StatusBadge } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { useCampaignBase, useCampaigns } from "@/features/campaigns/api";
import { formatBps, formatDate, formatINR } from "@/lib/format";
import type { CampaignStatus } from "@/lib/types";

const TABS: { value: CampaignStatus | ""; label: string }[] = [
  { value: "", label: "All" },
  { value: "active", label: "Active" },
  { value: "draft", label: "Drafts" },
  { value: "paused", label: "Paused" },
  { value: "completed", label: "Completed" },
];

export default function CampaignsPage() {
  const me = useMe();
  const isAdmin = me.data?.user.role === "admin";
  const base = useCampaignBase();
  const [status, setStatus] = useState<CampaignStatus | "">("");
  const [q, setQ] = useState("");
  const [managedOnly, setManagedOnly] = useState(false);
  const [page, setPage] = useState(1);
  const query = useCampaigns({ status, q, managed: managedOnly ? true : undefined, page });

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
        {isAdmin && (
          <>
            <input
              type="search"
              className={clsx(inputClasses, "max-w-xs")}
              placeholder="Search campaign or business"
              aria-label="Search campaigns"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
            />
            <label className="flex items-center gap-2 text-sm font-semibold">
              <input type="checkbox" className="h-4 w-4 accent-forest" checked={managedOnly} onChange={(e) => setManagedOnly(e.target.checked)} />
              Managed only
            </label>
          </>
        )}
      </div>
      <QueryState query={query}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={status ? "No campaigns here" : "No campaigns yet"}
              description="Create a campaign, then find influencers whose followers live near you."
              action={<ButtonLink to={`${base}/new`}>Create a campaign</ButtonLink>}
            />
          ) : (
            <>
              <Card className="p-0">
                <ul className="divide-y divide-line">
                  {data.items.map((c) => (
                    <li key={c.id}>
                      <Link to={`${base}/${c.id}`} className="flex flex-wrap items-center gap-3 px-5 py-4 hover:bg-cream">
                        <div className="min-w-0 flex-1">
                          <p className="font-bold">
                            {c.title} {c.is_managed && <Badge tone="dark">Managed</Badge>}
                          </p>
                          <p className="truncate text-sm text-muted">
                            {isAdmin && `${c.business_name} · `}
                            {c.offer_text}
                          </p>
                          <p className="text-xs text-muted">
                            {formatDate(c.starts_at)} – {formatDate(c.ends_at)} · {formatBps(c.default_commission_bps)} ·
                            budget {formatINR(c.budget_paise)}
                          </p>
                        </div>
                        <div className="flex flex-col items-end gap-1 text-right text-xs text-muted">
                          <StatusBadge status={c.status} />
                          <span>
                            {c.accepted_deals} live · {c.open_proposals} pending
                          </span>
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
