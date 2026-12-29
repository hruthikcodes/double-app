import { Navigate } from "react-router";

import { FocusLayout, Steps } from "@/components/layout/AppShell";
import { Alert, ButtonLink, Card, PageSpinner, useToast } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { useAddBranch, useCreateBusiness, useMyBusiness } from "@/features/business/api";
import { BranchForm } from "@/features/business/BranchForm";
import { BusinessForm } from "@/features/business/BusinessForm";
import { errorMessage } from "@/lib/api";
import { isBrandCategory } from "@/lib/types";

export default function BusinessOnboardingPage() {
  const me = useMe();
  const business = useMyBusiness();
  const create = useCreateBusiness();
  const addBranch = useAddBranch(business.data?.id ?? "");
  const toast = useToast();

  if (me.data?.user.role !== "business_owner") return <Navigate to="/app" replace />;
  if (business.isPending) return <PageSpinner />;
  // Brands and agencies run Launch Campaigns across many pages; they don't need a branch.
  const brand = isBrandCategory(business.data?.category);
  const step = !business.data ? 0 : business.data.branches.length === 0 && !brand ? 1 : 2;

  return (
    <FocusLayout>
      <Steps steps={brand ? ["Your brand", "Done"] : ["Your business", "First branch", "Done"]} current={brand && step === 2 ? 1 : step} />
      {step === 0 && (
        <Card>
          <h1 className="text-2xl font-extrabold tracking-tight">Tell us about your business</h1>
          <p className="mb-5 mt-1 text-muted">
            This is what creators and customers see on offers. Studios, agencies and brands: pick your type under “Brand or agency”.
          </p>
          {create.isError && (
            <div className="mb-4">
              <Alert tone="error">{errorMessage(create.error)}</Alert>
            </div>
          )}
          <BusinessForm submitLabel="Continue" loading={create.isPending} onSubmit={(v) => create.mutate(v)} />
        </Card>
      )}
      {step === 1 && (
        <Card>
          <h1 className="text-2xl font-extrabold tracking-tight">Add your first branch</h1>
          <p className="mb-5 mt-1 text-muted">
            We use the area to find influencers whose followers live nearby. Customers redeem codes at branches.
          </p>
          <BranchForm
            submitLabel="Add branch"
            loading={addBranch.isPending}
            onSubmit={(v) => addBranch.mutate(v, { onError: (e) => toast.error(errorMessage(e)) })}
          />
        </Card>
      )}
      {step === 2 && business.data && (
        <Card className="text-center">
          <p className="mx-auto mb-4 inline-block rounded-full bg-lime px-3 py-1 text-sm font-bold">You're set up</p>
          <h1 className="text-2xl font-extrabold tracking-tight">{business.data.name} is ready on NextBanyan</h1>
          <p className="mx-auto mt-2 max-w-md text-muted">
            {brand
              ? "Next, plan a launch campaign: pick an industry and a budget, and NextBanyan suggests the right mix of pages."
              : "Next, create a campaign: pick the areas and ages you want to reach, and we'll suggest influencers with followers there."}
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <ButtonLink to={brand ? "/app/launch/new" : "/app/dashboard"} size="lg">
              {brand ? "Plan a launch campaign" : "Go to your dashboard"}
            </ButtonLink>
            <ButtonLink to={brand ? "/app/dashboard" : "/app/business"} variant="secondary" size="lg">
              {brand ? "Go to your dashboard" : "Add staff or branches"}
            </ButtonLink>
          </div>
        </Card>
      )}
    </FocusLayout>
  );
}
