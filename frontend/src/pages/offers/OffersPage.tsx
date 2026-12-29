import clsx from "clsx";
import { useState } from "react";
import { Link } from "react-router";

import { ButtonLink, Card, EmptyState, PageHeader, Pager, QueryState, StatusBadge } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { BOOKING_TONE, bookingStatus, useMyBookings } from "@/features/launch/api";
import { formatDate, formatDateTime, formatINR } from "@/lib/format";

const TABS = [
  { value: "offers", label: "New offers" },
  { value: "active", label: "In progress" },
  { value: "done", label: "Done" },
] as const;

export default function OffersPage() {
  const isDesigner = useMe().data?.influencer?.account_type === "designer";
  const [view, setView] = useState<(typeof TABS)[number]["value"]>("offers");
  const [page, setPage] = useState(1);
  const query = useMyBookings({ view, page });

  return (
    <>
      <PageHeader
        eyebrow="Launch Campaigns"
        title="Brand offers"
        description={
          isDesigner
            ? "Fixed offers from brands, studios and agencies: a fee for each design they approve. Their pages post it."
            : "Fixed offers from brands, studios and agencies: a guaranteed fee for each verified post, plus a bonus when you hit the target."
        }
      />
      <div role="tablist" aria-label="Offers" className="mb-4 flex w-fit flex-wrap gap-1 rounded-full bg-paper p-1 ring-1 ring-line">
        {TABS.map((t) => (
          <button
            key={t.value}
            role="tab"
            aria-selected={view === t.value}
            className={clsx("rounded-full px-3.5 py-1.5 text-sm font-semibold", view === t.value ? "bg-ink text-cream" : "text-ink hover:bg-mint/60")}
            onClick={() => {
              setView(t.value);
              setPage(1);
            }}
          >
            {t.label}
          </button>
        ))}
      </div>
      <QueryState query={query}>
        {(data) =>
          data.items.length === 0 ? (
            <EmptyState
              title={view === "offers" ? "No new offers right now" : view === "active" ? "Nothing in progress" : "Nothing here yet"}
              description={
                view === "offers"
                  ? isDesigner
                    ? "Offers go to verified designers whose account is confirmed. Keep your portfolio, languages and price up to date so brands find you."
                    : "Offers go to verified pages whose owner is confirmed. Keep your languages, reach and rates up to date so brands find you."
                  : "Bookings you accept show up here until they're paid."
              }
              action={
                view === "offers" ? (
                  <ButtonLink to="/app/profile" variant="secondary">
                    Update your profile
                  </ButtonLink>
                ) : undefined
              }
            />
          ) : (
            <>
              <ul className="flex flex-col gap-3">
                {data.items.map((b) => (
                  <li key={b.id}>
                    <Link to={`/app/offers/${b.id}`} className="block">
                      <Card className={clsx("transition-colors hover:bg-cream", b.awaiting === "page" && "border-2 border-lime")}>
                        <div className="flex flex-wrap items-start justify-between gap-3">
                          <div className="min-w-0">
                            <p className="text-sm font-semibold text-forest">{b.campaign.business_name}</p>
                            <p className="text-lg font-extrabold tracking-tight">{b.campaign.title}</p>
                            <p className="text-sm text-muted">
                              {b.wave.name} ·{" "}
                              {b.design_due_at ? (
                                `one design by ${formatDateTime(b.design_due_at)}`
                              ) : (
                                <>
                                  post {formatDate(b.wave.publish_from)}
                                  {formatDate(b.wave.publish_from) !== formatDate(b.wave.publish_until) ? ` – ${formatDate(b.wave.publish_until)}` : ""}
                                </>
                              )}
                            </p>
                          </div>
                          <div className="text-right">
                            <p className="text-xl font-extrabold tabular-nums text-forest">{formatINR(b.base_paise)}</p>
                            {b.bonus_paise > 0 && <p className="text-xs text-muted">+ {formatINR(b.bonus_paise)} bonus</p>}
                          </div>
                        </div>
                        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
                          <StatusBadge status={BOOKING_TONE[b.status] ?? b.status} label={bookingStatus(b, "page")} />
                          <p className="text-xs text-muted">
                            {b.status === "offered" ? `Reply by ${formatDateTime(b.offer_expires_at)}` : b.next_step}
                          </p>
                        </div>
                      </Card>
                    </Link>
                  </li>
                ))}
              </ul>
              <Pager page={page} pageSize={data.page_size} total={data.total} onChange={setPage} />
            </>
          )
        }
      </QueryState>
    </>
  );
}
