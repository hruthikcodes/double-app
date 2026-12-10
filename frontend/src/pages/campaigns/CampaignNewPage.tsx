import { useNavigate } from "react-router";

import { PageHeader, useToast } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { useCampaignBase, useCreateCampaign } from "@/features/campaigns/api";
import { CampaignForm } from "@/features/campaigns/CampaignForm";

export default function CampaignNewPage() {
  const me = useMe();
  const create = useCreateCampaign();
  const navigate = useNavigate();
  const base = useCampaignBase();
  const toast = useToast();
  const isAdmin = me.data?.user.role === "admin";
  return (
    <>
      <PageHeader
        eyebrow={isAdmin ? "Managed campaign" : "New campaign"}
        title="Create a campaign"
        description="Set the offer and the audience you want to reach. You can invite influencers next."
      />
      <CampaignForm
        isAdmin={isAdmin}
        submitting={create.isPending}
        error={create.error}
        onSubmit={(body, launch) =>
          create.mutate(
            { body, launch },
            {
              onSuccess: (c) => {
                toast.success(launch ? "Campaign launched." : "Draft saved.");
                navigate(`${base}/${c.id}/find`);
              },
            },
          )
        }
      />
    </>
  );
}
