import { useState } from "react";
import { Navigate } from "react-router";

import { FocusLayout, Steps } from "@/components/layout/AppShell";
import { Alert, Button, ButtonLink, Card, PageSpinner } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { useCreateProfile, useMyProfile, useSetAudience } from "@/features/influencer/api";
import { AudienceEditor } from "@/features/influencer/AudienceEditor";
import { InsightsUploader } from "@/features/influencer/InsightsUploader";
import { OwnershipCard } from "@/features/influencer/OwnershipCard";
import { PortfolioEditor } from "@/features/influencer/PortfolioEditor";
import { ProfileForm } from "@/features/influencer/ProfileForm";
import { errorMessage } from "@/lib/api";
import type { InfluencerProfile } from "@/lib/types";

/** 0 profile, 1 audience, 2 insights, 3 done. Designers have a portfolio (1) instead of 1 and 2. */
function stepFor(p: InfluencerProfile | null): number {
  if (!p) return 0;
  if (p.account_type === "designer") return p.submitted_at ? 3 : 1;
  const hasAudience = p.audience.cities.length + p.audience.localities.length + p.audience.ages.length > 0;
  if (!hasAudience) return 1;
  if (!p.submitted_at) return 2;
  return 3;
}

export default function InfluencerOnboardingPage() {
  const me = useMe();
  const profile = useMyProfile();
  const create = useCreateProfile();
  const setAudience = useSetAudience();
  const [override, setOverride] = useState<number | null>(null);

  if (me.data?.user.role !== "influencer") return <Navigate to="/app" replace />;
  if (profile.isPending) return <PageSpinner />;
  const p = profile.data ?? null;
  const step = override ?? stepFor(p);
  const isDesigner = p?.account_type === "designer";

  return (
    <FocusLayout>
      {isDesigner ? (
        <Steps steps={["Profile", "Portfolio", "Done"]} current={step === 3 ? 2 : step} />
      ) : (
        <Steps steps={["Profile", "Audience", "Insights", "Done"]} current={step} />
      )}
      {step === 0 && (
        <Card>
          <h1 className="text-2xl font-extrabold tracking-tight">Create your creator, page or designer profile</h1>
          <p className="mb-5 mt-1 text-muted">
            Influencers and pages of every kind are welcome: meme, movie, city, college, auto, fashion and news pages too. Even a
            small local following can earn, and meme pages can earn steadily without ever showing their face. If you make memes, join as
            a designer: you need a portfolio, not followers.
          </p>
          {create.isError && (
            <div className="mb-4">
              <Alert tone="error">{errorMessage(create.error)}</Alert>
            </div>
          )}
          <ProfileForm submitLabel="Continue" loading={create.isPending} onSubmit={(v) => create.mutate(v)} />
        </Card>
      )}
      {step === 1 && p && isDesigner && (
        <Card>
          <h1 className="text-2xl font-extrabold tracking-tight">Show your best memes</h1>
          <p className="mb-5 mt-1 text-muted">Add 3 to 8 pieces you made yourself. The NextBanyan team looks at them before brands do.</p>
          <PortfolioEditor profile={p} />
        </Card>
      )}
      {step === 1 && !isDesigner && (
        <Card>
          <h1 className="text-2xl font-extrabold tracking-tight">Where do your followers live?</h1>
          <p className="mb-5 mt-1 text-muted">This is how local businesses find you. Be accurate: we check it against your screenshot.</p>
          {setAudience.isError && (
            <div className="mb-4">
              <Alert tone="error">{errorMessage(setAudience.error)}</Alert>
            </div>
          )}
          <AudienceEditor
            initial={p?.audience}
            submitLabel="Save and continue"
            loading={setAudience.isPending}
            onSubmit={(v) => setAudience.mutate(v, { onSuccess: () => setOverride(null) })}
          />
        </Card>
      )}
      {step === 2 && p && (
        <Card>
          <h1 className="text-2xl font-extrabold tracking-tight">Upload your insights screenshot</h1>
          <p className="mb-5 mt-1 text-muted">We use it once to verify your audience numbers.</p>
          <InsightsUploader profileId={p.id} hasExisting={p.has_insights} submitLabel="Submit for verification" onDone={() => setOverride(null)} />
          <Button variant="ghost" size="sm" className="mt-4" onClick={() => setOverride(1)}>
            ← Back to audience
          </Button>
        </Card>
      )}
      {step === 3 && p && (
        <Card className="text-center">
          <p className="mx-auto mb-4 inline-block rounded-full bg-mint px-3 py-1 text-sm font-bold text-forest">Pending verification</p>
          <h1 className="text-2xl font-extrabold tracking-tight">Thanks, @{p.handle}!</h1>
          <p className="mx-auto mt-2 max-w-md text-muted">
            {isDesigner
              ? "The NextBanyan team will look at your portfolio, usually within a day. You'll get a notification when you're verified and brands can start offering you design work."
              : "The NextBanyan team will check your screenshot, usually within a day. You'll get a notification when you're verified and businesses can start sending you proposals."}
          </p>
          <div className="mt-6 text-left">
            <OwnershipCard profile={p} />
          </div>
          <div className="mt-6 flex justify-center">
            <ButtonLink to="/app/dashboard" size="lg">
              Go to your dashboard
            </ButtonLink>
          </div>
        </Card>
      )}
    </FocusLayout>
  );
}
