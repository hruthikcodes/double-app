import { ButtonLink, PageHeader, QueryState } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { useLaunchEarnings } from "@/features/launch/api";
import { LaunchEarningsCard } from "@/features/launch/LaunchEarningsCard";
import { useInfluencerReport } from "@/features/reports/api";
import { LocalEarnings } from "@/features/reports/LocalEarnings";

export default function EarningsPage() {
  const report = useInfluencerReport();
  const launch = useLaunchEarnings();
  const isDesigner = useMe().data?.influencer?.account_type === "designer";

  return (
    <QueryState query={report}>
      {(r) => (
        <>
          <PageHeader
            eyebrow="Earnings"
            title="Your earnings"
            description={
              isDesigner
                ? "NextBanyan pays your fee for each design a brand approves."
                : "Launch Campaign fees are paid by NextBanyan. Local Promotion commission is paid by each business directly."
            }
            action={
              <ButtonLink to={`/i/${r.handle}`} variant="secondary" size="sm">
                View public profile
              </ButtonLink>
            }
          />
          <div className="flex flex-col gap-5">
            {launch.data && <LaunchEarningsCard earnings={launch.data} isDesigner={isDesigner} />}
            {(!isDesigner || r.deals.length > 0) && <LocalEarnings report={r} />}
          </div>
        </>
      )}
    </QueryState>
  );
}
