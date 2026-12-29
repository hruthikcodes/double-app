import { Link } from "react-router";

import { Alert, ButtonLink, Card, CardHeader, PageHeader, QueryState, Stat, StatusBadge } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { ConfirmEmailNotice } from "@/features/auth/UpdatesCard";
import { useMyBusiness } from "@/features/business/api";
import { useDeals } from "@/features/deals/api";
import { DealRow } from "@/features/deals/DealRow";
import { useMyProfile } from "@/features/influencer/api";
import { AudienceSummary } from "@/features/influencer/AudienceSummary";
import { PortfolioGrid } from "@/features/influencer/PortfolioEditor";
import { LAUNCH_STATUS_TEXT, useLaunchCampaigns, useMyBookings } from "@/features/launch/api";
import { VerificationBanner } from "@/features/influencer/VerificationBanner";
import { useInfluencerReport } from "@/features/reports/api";
import { BusinessResults } from "@/features/reports/BusinessResults";
import { formatINR, formatNumber } from "@/lib/format";
import { isBrandCategory, type DealStatus } from "@/lib/types";

function DealList({
  title,
  status,
  perspective,
  empty,
  hideWhenEmpty = false,
}: {
  title: string;
  status: DealStatus;
  perspective: "business" | "influencer";
  empty: string;
  hideWhenEmpty?: boolean;
}) {
  const deals = useDeals({ status, page: 1 });
  if (hideWhenEmpty && deals.data?.items.length === 0) return null;
  return (
    <Card>
      <CardHeader
        title={title}
        action={
          <ButtonLink to="/app/deals" variant="ghost" size="sm">
            All deals
          </ButtonLink>
        }
      />
      <QueryState query={deals}>
        {(data) =>
          data.items.length === 0 ? (
            <p className="text-sm text-muted">{empty}</p>
          ) : (
            <ul className="-mx-5 divide-y divide-line sm:-mx-6">
              {data.items.slice(0, 5).map((d) => (
                <DealRow key={d.id} deal={d} perspective={perspective} />
              ))}
            </ul>
          )
        }
      </QueryState>
    </Card>
  );
}

export default function DashboardPage() {
  const me = useMe();
  const role = me.data?.user.role;
  return (
    <>
      <ConfirmEmailNotice />
      {role === "business_owner" ? <OwnerHome /> : role === "influencer" ? <InfluencerHome /> : <StaffHome />}
    </>
  );
}

function LaunchSummary({ brand }: { brand: boolean }) {
  const campaigns = useLaunchCampaigns({ page: 1 });
  const items = campaigns.data?.items ?? [];
  if (!brand && items.length === 0) return null;
  return (
    <Card>
      <CardHeader
        title="Launch campaigns"
        description="Promote a release through many pages at once."
        action={
          <ButtonLink to="/app/launch/new" size="sm" variant={brand ? "primary" : "secondary"}>
            Plan one
          </ButtonLink>
        }
      />
      {items.length === 0 ? (
        <p className="text-sm text-muted">No launch campaigns yet. Pick an industry and a budget; NextBanyan suggests the right pages.</p>
      ) : (
        <ul className="-my-2 divide-y divide-line">
          {items.slice(0, 5).map((c) => (
            <li key={c.id}>
              <Link to={`/app/launch/${c.id}`} className="flex items-center justify-between gap-3 py-2.5 hover:bg-cream">
                <span className="min-w-0 truncate font-semibold">{c.title}</span>
                <span className="shrink-0 text-sm text-muted">
                  {c.pages_committed}/{c.pages_needed} pages · <StatusBadge status={c.status} label={LAUNCH_STATUS_TEXT[c.status]} />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function OwnerHome() {
  const me = useMe();
  const brand = isBrandCategory(me.data?.business?.category);
  if (brand) return <BrandHome />;
  return <LocalOwnerHome />;
}

function BrandHome() {
  const me = useMe();
  return (
    <>
      <PageHeader
        eyebrow="Dashboard"
        title={me.data?.business?.name ?? "Your brand"}
        description="Launch campaigns: dozens of relevant pages, one brief, pay only for what's delivered."
        action={<ButtonLink to="/app/launch/new">Plan a launch campaign</ButtonLink>}
      />
      <LaunchSummary brand />
    </>
  );
}

function LocalOwnerHome() {
  const business = useMyBusiness();
  return (
    <QueryState query={business}>
      {(b) => (
        <>
          <PageHeader
            eyebrow="Dashboard"
            title={b?.name ?? "Your business"}
            description="Sales from your influencer campaigns, checked for duplicates and refunds."
            action={<ButtonLink to="/app/campaigns/new">New campaign</ButtonLink>}
          />
          <div className="flex flex-col gap-5">
            <DealList
              title="Counter-offers waiting for you"
              status="countered"
              perspective="business"
              empty="No counter-offers right now."
              hideWhenEmpty
            />
            {b && <BusinessResults scope={{}} campaignLink={(id) => `/app/campaigns/${id}`} />}
            <LaunchSummary brand={false} />
            <div className="grid gap-5 lg:grid-cols-2">
              <DealList title="Live influencer deals" status="accepted" perspective="business" empty="No live deals yet." />
              <Card>
                <CardHeader
                  title="Your branches"
                  action={
                    <ButtonLink to="/app/business" variant="secondary" size="sm">
                      Manage
                    </ButtonLink>
                  }
                />
                <dl className="grid grid-cols-2 gap-3">
                  <Stat label="Branches" value={b?.branches.length ?? 0} />
                  <Stat label="Areas" value={new Set(b?.branches.map((br) => br.locality.name)).size} />
                </dl>
              </Card>
            </div>
          </div>
        </>
      )}
    </QueryState>
  );
}

function InfluencerResults() {
  const report = useInfluencerReport();
  const r = report.data;
  if (!r) return null;
  return (
    <Card className="lg:col-span-2">
      <CardHeader
        title="Your results"
        description="Only verified bills count toward your commission."
        action={
          <ButtonLink to="/app/earnings" variant="secondary" size="sm">
            Earnings
          </ButtonLink>
        }
      />
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Verified bills" value={formatNumber(r.totals.verified_bills)} hint={`${formatNumber(r.totals.codes_issued)} codes issued`} />
        <Stat label="Sales generated" value={formatINR(r.totals.sales_paise)} />
        <Stat label="Commission earned" value={formatINR(r.earned_paise)} />
        <Stat label="Still to be paid" value={formatINR(r.outstanding_paise)} />
      </dl>
      {r.unconfirmed_payouts > 0 && (
        <div className="mt-4">
          <Alert tone="info" title="Payments to confirm">
            {r.unconfirmed_payouts === 1 ? "A business recorded a payment to you." : `Businesses recorded ${r.unconfirmed_payouts} payments to you.`}{" "}
            <ButtonLink to="/app/earnings" size="sm" variant="secondary" className="mt-2">
              Confirm received
            </ButtonLink>
          </Alert>
        </div>
      )}
    </Card>
  );
}

function InfluencerHome() {
  const profile = useMyProfile();
  return (
    <QueryState query={profile}>
      {(p) =>
        p ? (
          <>
            <PageHeader
              eyebrow="Dashboard"
              title={`Hi, ${p.display_name}`}
              description={p.account_type === "designer" ? `@${p.handle} · meme designer` : `@${p.handle} · ${formatNumber(p.follower_count)} followers`}
            />
            <div className="mb-5">
              <VerificationBanner profile={p} />
            </div>
            {p.account_type === "designer" ? (
              <div className="grid gap-5 lg:grid-cols-2">
                <NewOffers isDesigner />
                <Card className="lg:col-span-2">
                  <CardHeader
                    title="Your portfolio"
                    action={
                      <ButtonLink to="/app/profile" variant="secondary" size="sm">
                        Edit
                      </ButtonLink>
                    }
                  />
                  {p.portfolio.length > 0 ? (
                    <PortfolioGrid profileId={p.id} imageIds={p.portfolio.map((i) => i.id)} handle={p.handle} className="grid grid-cols-3 gap-3 sm:grid-cols-4 lg:grid-cols-8" />
                  ) : (
                    <p className="text-sm text-muted">Nothing here yet. Add at least 3 pieces of your work.</p>
                  )}
                </Card>
              </div>
            ) : (
              <div className="grid gap-5 lg:grid-cols-2">
                {p.verification_status === "verified" && <InfluencerResults />}
                <NewOffers />
                <DealList
                  title="New proposals"
                  status="proposed"
                  perspective="influencer"
                  empty="No new proposals. Verified profiles appear in businesses' searches."
                />
                <DealList title="Live offers" status="accepted" perspective="influencer" empty="No live offers yet." />
                <Card className="lg:col-span-2">
                  <CardHeader
                    title="Your audience"
                    action={
                      <ButtonLink to="/app/profile" variant="secondary" size="sm">
                        Edit
                      </ButtonLink>
                    }
                  />
                  <AudienceSummary audience={p.audience} />
                </Card>
              </div>
            )}
          </>
        ) : (
          <Alert tone="warn" title="Finish setting up">
            <ButtonLink to="/app/onboarding/influencer" size="sm" className="mt-2">
              Create your profile
            </ButtonLink>
          </Alert>
        )
      }
    </QueryState>
  );
}

function NewOffers({ isDesigner = false }: { isDesigner?: boolean }) {
  const offers = useMyBookings({ view: "offers", page: 1 });
  const active = useMyBookings({ view: "active", page: 1 });
  const todo = (active.data?.items ?? []).filter((b) => b.awaiting === "page");
  const items = [...(offers.data?.items ?? []), ...todo];
  return (
    <Card className="lg:col-span-2">
      <CardHeader
        title="Brand offers"
        description={
          isDesigner
            ? "Launch Campaigns: a fixed fee for each design the brand approves."
            : "Launch Campaigns: a fixed fee per verified post, plus a bonus for results."
        }
        action={
          <ButtonLink to="/app/offers" variant="secondary" size="sm">
            All offers
          </ButtonLink>
        }
      />
      {items.length === 0 ? (
        <p className="text-sm text-muted">Nothing waiting on you. Offers arrive when brands launch campaigns that match your {isDesigner ? "work" : "audience"}.</p>
      ) : (
        <ul className="-my-2 divide-y divide-line">
          {items.slice(0, 5).map((b) => (
            <li key={b.id}>
              <Link to={`/app/offers/${b.id}`} className="flex flex-wrap items-center justify-between gap-3 py-2.5 hover:bg-cream">
                <span className="min-w-0">
                  <span className="block font-semibold">{b.campaign.title}</span>
                  <span className="text-sm text-muted">
                    {b.campaign.business_name} · {b.wave.name} · {b.status === "offered" ? "new offer" : b.next_step}
                  </span>
                </span>
                <span className="font-bold text-forest">{formatINR(b.max_earnings_paise)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function StaffHome() {
  const me = useMe();
  const branches = me.data?.staff_branches ?? [];
  return (
    <>
      <PageHeader eyebrow="Staff" title={`Hi, ${me.data?.user.full_name ?? ""}`} description="You redeem NextBanyan codes at checkout." />
      <Card>
        <CardHeader title="Your branches" />
        {branches.length === 0 ? (
          <p className="text-muted">You're not assigned to a branch yet. Ask the owner to add you.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {branches.map((b) => (
              <li key={b.id} className="rounded-2xl bg-cream px-4 py-3">
                <p className="font-bold">{b.business_name}</p>
                <p className="text-sm text-muted">
                  {b.name} · {b.locality_name}
                </p>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}
