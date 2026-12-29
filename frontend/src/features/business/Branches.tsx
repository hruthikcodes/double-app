import clsx from "clsx";
import { useState } from "react";

import { PinIcon } from "@/components/icons";
import { Badge, Button, Card, CardHeader, inputClasses, useToast } from "@/components/ui";
import { useSetPricingPlan } from "@/features/admin/api";
import { errorMessage } from "@/lib/api";
import type { Branch, Business, PricingPlan } from "@/lib/types";

import { useAddBranch, useUpdateBranch } from "./api";
import { BranchForm } from "./BranchForm";

function PlanSelect({ branch }: { branch: Branch }) {
  const setPlan = useSetPricingPlan();
  const toast = useToast();
  return (
    <label className="mt-2 flex items-center gap-2 text-sm">
      <span className="font-semibold">Plan</span>
      <select
        className={clsx(inputClasses, "py-1.5")}
        value={branch.pricing_plan}
        disabled={setPlan.isPending}
        onChange={(e) =>
          setPlan.mutate(
            { id: branch.id, pricing_plan: e.target.value as PricingPlan },
            {
              onSuccess: () => toast.success("Plan updated. New bills use it from now on."),
              onError: (err) => toast.error(errorMessage(err)),
            },
          )
        }
      >
        <option value="per_bill">Per verified bill</option>
        <option value="subscription">Monthly subscription (₹0 per bill)</option>
      </select>
    </label>
  );
}

/** `forTeam`: shown to the NextBanyan team, who also decide the plan. */
export function Branches({ business, forTeam }: { business: Business; forTeam?: boolean }) {
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Branch | null>(null);
  const add = useAddBranch(business.id);
  const update = useUpdateBranch();
  const toast = useToast();
  return (
    <Card>
      <CardHeader
        title="Branches"
        description="Codes can be redeemed at the branches you pick for each campaign."
        action={
          !adding && (
            <Button size="sm" variant="secondary" onClick={() => setAdding(true)}>
              Add branch
            </Button>
          )
        }
      />
      {adding && (
        <div className="mb-5 rounded-2xl bg-cream p-4">
          <BranchForm
            submitLabel="Add branch"
            loading={add.isPending}
            onCancel={() => setAdding(false)}
            onSubmit={(v) =>
              add.mutate(v, {
                onSuccess: () => {
                  setAdding(false);
                  toast.success("Branch added.");
                },
                onError: (e) => toast.error(errorMessage(e)),
              })
            }
          />
        </div>
      )}
      <ul className="flex flex-col gap-3">
        {business.branches.map((b) => (
          <li key={b.id} className="rounded-2xl border border-line p-4">
            {editing?.id === b.id ? (
              <BranchForm
                initial={b}
                submitLabel="Save branch"
                loading={update.isPending}
                onCancel={() => setEditing(null)}
                onSubmit={(v) =>
                  update.mutate(
                    { id: b.id, ...v },
                    { onSuccess: () => setEditing(null), onError: (e) => toast.error(errorMessage(e)) },
                  )
                }
              />
            ) : (
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="font-bold">{b.name}</p>
                  <p className="flex items-center gap-1 text-sm text-muted">
                    <PinIcon size={14} className="text-coral" /> {b.locality.name}, {b.locality.city.name}
                  </p>
                  <p className="text-sm text-muted">{b.address}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {!forTeam && (
                      <Badge tone={b.pricing_plan === "subscription" ? "dark" : "neutral"}>
                        {b.pricing_plan === "subscription" ? "Subscription plan" : "Pay per verified bill"}
                      </Badge>
                    )}
                    {!b.is_active && <Badge tone="coral">Inactive</Badge>}
                  </div>
                  {forTeam && <PlanSelect branch={b} />}
                </div>
                <div className="flex gap-2">
                  <Button size="sm" variant="ghost" onClick={() => setEditing(b)}>
                    Edit
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      update.mutate({ id: b.id, is_active: !b.is_active }, { onError: (e) => toast.error(errorMessage(e)) })
                    }
                  >
                    {b.is_active ? "Deactivate" : "Activate"}
                  </Button>
                </div>
              </div>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}
