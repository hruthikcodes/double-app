import { Alert, ButtonLink, Card, CardHeader, PageHeader, QueryState, Stat } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { useMyBusiness } from "@/features/business/api";
import { useMyProfile } from "@/features/influencer/api";
import { AudienceSummary } from "@/features/influencer/AudienceSummary";
import { VerificationBanner } from "@/features/influencer/VerificationBanner";
import { formatNumber } from "@/lib/format";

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
          <PageHeader eyebrow="Dashboard" title={b?.name ?? "Your business"} description="Find influencers whose followers live near you." />
          <Card>
            <CardHeader title="Your branches" action={<ButtonLink to="/app/business" variant="secondary" size="sm">Manage</ButtonLink>} />
            <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <Stat label="Branches" value={b?.branches.length ?? 0} />
              <Stat label="Areas" value={new Set(b?.branches.map((br) => br.locality.name)).size} />
            </dl>
          </Card>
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
            <Card>
              <CardHeader title="Your audience" action={<ButtonLink to="/app/profile" variant="secondary" size="sm">Edit</ButtonLink>} />
              <AudienceSummary audience={p.audience} />
            </Card>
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
