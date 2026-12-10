import { Alert, ButtonLink, Card, CardHeader, PageHeader, QueryState, Stat } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { useMyBusiness } from "@/features/business/api";
import { useDeals } from "@/features/deals/api";
import { DealRow } from "@/features/deals/DealRow";
import { useMyProfile } from "@/features/influencer/api";
import { AudienceSummary } from "@/features/influencer/AudienceSummary";
import { VerificationBanner } from "@/features/influencer/VerificationBanner";
import { formatNumber } from "@/lib/format";
import type { DealStatus } from "@/lib/types";

function DealList({
  title,
  status,
  perspective,
  empty,
}: {
  title: string;
  status: DealStatus;
  perspective: "business" | "influencer";
  empty: string;
}) {
  const deals = useDeals({ status, page: 1 });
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
  if (role === "business_owner") return <OwnerHome />;
  if (role === "influencer") return <InfluencerHome />;
  return <StaffHome />;
}

function OwnerHome() {
  const business = useMyBusiness();
  return (
    <QueryState query={business}>
      {(b) => (
        <>
          <PageHeader
            eyebrow="Dashboard"
            title={b?.name ?? "Your business"}
            description="Find influencers whose followers live near you."
            action={<ButtonLink to="/app/campaigns/new">New campaign</ButtonLink>}
          />
          <div className="grid gap-5 lg:grid-cols-2">
            <DealList
              title="Counter-offers waiting for you"
              status="countered"
              perspective="business"
              empty="No counter-offers right now."
            />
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
        </>
      )}
    </QueryState>
  );
}

function InfluencerHome() {
  const profile = useMyProfile();
  return (
    <QueryState query={profile}>
      {(p) =>
        p ? (
          <>
            <PageHeader eyebrow="Dashboard" title={`Hi, ${p.display_name}`} description={`@${p.handle} · ${formatNumber(p.follower_count)} followers`} />
            <div className="mb-5">
              <VerificationBanner profile={p} />
            </div>
            <div className="grid gap-5 lg:grid-cols-2">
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

function StaffHome() {
  const me = useMe();
  const branches = me.data?.staff_branches ?? [];
  return (
    <>
      <PageHeader eyebrow="Staff" title={`Hi, ${me.data?.user.full_name ?? ""}`} description="You redeem Double codes at checkout." />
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
