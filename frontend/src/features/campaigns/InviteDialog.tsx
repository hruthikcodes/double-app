import { useState } from "react";
import { useNavigate } from "react-router";

import { Alert, Button, Dialog, TextAreaField, TextField, useToast } from "@/components/ui";
import { usePropose } from "@/features/deals/api";
import { errorMessage } from "@/lib/api";
import { rupeesToPaise } from "@/lib/format";
import { bpsToPercentInput, percentToBps } from "@/lib/percent";
import type { Campaign, MatchResult } from "@/lib/types";

export function InviteDialog({
  campaign,
  match,
  onClose,
}: {
  campaign: Campaign;
  match: MatchResult;
  onClose: () => void;
}) {
  const propose = usePropose(campaign.id);
  const toast = useToast();
  const navigate = useNavigate();
  const [commission, setCommission] = useState(bpsToPercentInput(campaign.default_commission_bps));
  const [budget, setBudget] = useState("");
  const [message, setMessage] = useState(
    `Hi ${match.display_name}! We'd love you to share “${campaign.offer_text}” with your followers near ${campaign.branches[0]?.locality_name ?? campaign.target_city.name}.`,
  );
  const bps = percentToBps(commission);
  const commissionError = bps == null || bps < 1 || bps > 5000 ? "Enter 0.01%–50%." : undefined;
  const budgetPaise = budget.trim() ? rupeesToPaise(budget) : null;
  const budgetError =
    budget.trim() && (budgetPaise == null || budgetPaise < 100)
      ? "Enter an amount in rupees."
      : budgetPaise != null && budgetPaise > campaign.budget_paise
        ? "Can't be more than the campaign budget."
        : undefined;

  return (
    <Dialog open onClose={onClose} title={`Invite @${match.handle}`}>
      <form
        noValidate
        className="mt-2 flex flex-col gap-4 text-ink"
        onSubmit={(e) => {
          e.preventDefault();
          if (commissionError || budgetError || bps == null) return;
          propose.mutate(
            { influencer_id: match.influencer_id, commission_bps: bps, budget_paise: budgetPaise, message: message.trim() || null },
            {
              onSuccess: (deal) => {
                toast.success(`Proposal sent to @${match.handle}.`);
                onClose();
                navigate(`/app/deals/${deal.id}`);
              },
            },
          );
        }}
      >
        {propose.isError && <Alert tone="error">{errorMessage(propose.error)}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="Commission"
            inputMode="decimal"
            suffix="%"
            value={commission}
            onChange={(e) => setCommission(e.target.value)}
            error={commissionError}
          />
          <TextField
            label="Their budget"
            optional
            inputMode="decimal"
            prefix="₹"
            hint="Caps this influencer's total commission."
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
            error={budgetError}
          />
        </div>
        <TextAreaField label="Message" optional value={message} onChange={(e) => setMessage(e.target.value)} maxLength={1000} />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={propose.isPending}>
            Send proposal
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
