import clsx from "clsx";
import { useState } from "react";

import { ButtonLink, Card, EmptyState, PageHeader, Pager, QueryState } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { useDeals } from "@/features/deals/api";
import { DealRow } from "@/features/deals/DealRow";
import type { DealStatus } from "@/lib/types";

export default function DealsPage() {
  const me = useMe();
  const isInfluencer = me.data?.user.role === "influencer";
  const tabs: { value: DealStatus | ""; label: string }[] = isInfluencer
    ? [
        { value: "proposed", label: "New proposals" },
        { value: "countered", label: "Your counter-offers" },
        { value: "accepted", label: "Live" },
        { value: "", label: "All" },
      ]
    : [
        { value: "countered", label: "Counter-offers" },
        { value: "proposed", label: "Sent" },
        { value: "accepted", label: "Live" },
        { value: "", label: "All" },
      ];
  const [status, setStatus] = useState<DealStatus | "">(tabs[0].value);
  const [page, setPage] = useState(1);
  const deals = useDeals({ status, page });

  return (
    <>
      <PageHeader
        title="Deals"
        description={
          isInfluencer
            ? "Proposals from local businesses. Accept, decline or suggest different terms."
            : "Every proposal you've sent and each influencer's reply."
        }
      />
      <div role="tablist" aria-label="Deal status" className="mb-4 flex w-fit flex-wrap gap-1 rounded-full bg-paper p-1 ring-1 ring-line">
        {tabs.map((t) => (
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
      <QueryState query={deals}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title="Nothing here yet"
              description={
                isInfluencer
                  ? "When a business invites you, the proposal shows up here and in your notifications."
                  : "Open a campaign and use Find influencers to send proposals."
              }
              action={!isInfluencer && <ButtonLink to="/app/campaigns">Go to campaigns</ButtonLink>}
            />
          ) : (
            <>
              <Card className="p-0">
                <ul className="divide-y divide-line">
                  {data.items.map((d) => (
                    <DealRow key={d.id} deal={d} perspective={isInfluencer ? "influencer" : "business"} />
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
