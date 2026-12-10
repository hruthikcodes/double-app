import { useNavigate, useParams } from "react-router";

import { PageHeader, QueryState, useToast } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { useCampaign, useCampaignBase, useUpdateCampaign } from "@/features/campaigns/api";
import { CampaignForm } from "@/features/campaigns/CampaignForm";

export default function CampaignEditPage() {
  const { id = "" } = useParams();
  const me = useMe();
  const campaign = useCampaign(id);
  const update = useUpdateCampaign(id);
  const navigate = useNavigate();
  const base = useCampaignBase();
  const toast = useToast();
  return (
    <QueryState query={campaign}>
      {(c) => (
        <>
          <PageHeader eyebrow={c.business_name} title={`Edit “${c.title}”`} />
          <CampaignForm
            initial={c}
            isAdmin={me.data?.user.role === "admin"}
            submitting={update.isPending}
            error={update.error}
            onSubmit={(body) => {
              const { business_id: _ignored, ...changes } = body;
              update.mutate(changes, {
                onSuccess: () => {
                  toast.success("Campaign saved.");
                  navigate(`${base}/${id}`);
                },
              });
            }}
          />
        </>
      )}
    </QueryState>
  );
}
