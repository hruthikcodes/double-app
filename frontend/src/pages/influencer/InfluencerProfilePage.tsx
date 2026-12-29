import { Navigate } from "react-router";

import { Card, CardHeader, PageHeader, QueryState, StatusBadge, useToast } from "@/components/ui";
import { useMyProfile, useSetAudience, useUpdateProfile } from "@/features/influencer/api";
import { AudienceEditor } from "@/features/influencer/AudienceEditor";
import { InsightsUploader } from "@/features/influencer/InsightsUploader";
import { OwnershipCard } from "@/features/influencer/OwnershipCard";
import { PortfolioEditor } from "@/features/influencer/PortfolioEditor";
import { ProfileForm } from "@/features/influencer/ProfileForm";
import { VerificationBanner } from "@/features/influencer/VerificationBanner";
import { errorMessage } from "@/lib/api";

export default function InfluencerProfilePage() {
  const profile = useMyProfile();
  const update = useUpdateProfile();
  const setAudience = useSetAudience();
  const toast = useToast();
  return (
    <QueryState query={profile}>
      {(p) =>
        !p ? (
          <Navigate to="/app/onboarding/influencer" replace />
        ) : (
          <>
            <PageHeader title="Your profile" description={`@${p.handle}`} action={<StatusBadge status={p.verification_status} />} />
            <div className="mb-5 flex flex-col gap-5">
              <VerificationBanner profile={p} />
              <OwnershipCard profile={p} />
            </div>
            <div className="grid gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader title="Profile" />
                <ProfileForm
                  key={p.id}
                  initial={p}
                  submitLabel="Save profile"
                  loading={update.isPending}
                  onSubmit={(v) =>
                    update.mutate(v, { onSuccess: () => toast.success("Profile saved."), onError: (e) => toast.error(errorMessage(e)) })
                  }
                />
              </Card>
              {p.account_type === "designer" ? (
                <Card>
                  <CardHeader title="Portfolio" description="Your best memes. This is what brands see before they offer you work." />
                  <PortfolioEditor profile={p} />
                </Card>
              ) : (
                <Card>
                  <CardHeader
                    title="Audience"
                    description={
                      p.verification_status === "verified"
                        ? "Changing these numbers sends your profile back for a quick re-check."
                        : undefined
                    }
                  />
                  <AudienceEditor
                    key={p.id}
                    initial={p.audience}
                    submitLabel="Save audience"
                    loading={setAudience.isPending}
                    onSubmit={(v) =>
                      setAudience.mutate(v, {
                        onSuccess: () => toast.success("Audience saved."),
                        onError: (e) => toast.error(errorMessage(e)),
                      })
                    }
                  />
                </Card>
              )}
            </div>
            {p.account_type !== "designer" && (
              <Card className="mt-5">
                <CardHeader title="Insights screenshot" description="Private: only you and the NextBanyan team can see it." />
                <InsightsUploader
                  profileId={p.id}
                  hasExisting={p.has_insights}
                  submitLabel={p.has_insights ? "Replace screenshot" : "Upload screenshot"}
                  onDone={() => toast.success("Screenshot uploaded.")}
                />
              </Card>
            )}
          </>
        )
      }
    </QueryState>
  );
}
