import { Navigate } from "react-router";

import { Alert, Card, CardHeader, PageHeader, QueryState, StatusBadge, useToast } from "@/components/ui";
import { useMyBusiness, useUpdateBusiness } from "@/features/business/api";
import { Branches } from "@/features/business/Branches";
import { BusinessForm } from "@/features/business/BusinessForm";
import { StaffSection } from "@/features/business/StaffSection";
import { errorMessage } from "@/lib/api";
import type { Business } from "@/lib/types";

export default function BusinessSettingsPage() {
  const business = useMyBusiness();
  return (
    <QueryState query={business}>
      {(data) => (data ? <Settings business={data} /> : <Navigate to="/app/onboarding/business" replace />)}
    </QueryState>
  );
}

function Settings({ business }: { business: Business }) {
  const update = useUpdateBusiness(business.id);
  const toast = useToast();
  return (
    <>
      <PageHeader
        title="Your business"
        description="Details, branches and the staff who redeem codes at checkout."
        action={<StatusBadge status={business.status} />}
      />
      {business.status === "suspended" && (
        <div className="mb-5">
          <Alert tone="warn" title="This business is suspended">
            Offers are paused. Contact the NextBanyan team to reactivate it.
          </Alert>
        </div>
      )}
      <div className="grid gap-5 lg:grid-cols-[1.1fr_1fr]">
        <Card>
          <CardHeader title="Details" />
          <BusinessForm
            initial={business}
            submitLabel="Save details"
            loading={update.isPending}
            onSubmit={(v) =>
              update.mutate(v, { onSuccess: () => toast.success("Saved."), onError: (e) => toast.error(errorMessage(e)) })
            }
          />
        </Card>
        <Branches business={business} />
      </div>
      <div className="mt-5">
        <StaffSection business={business} />
      </div>
    </>
  );
}
