import { useState } from "react";

import { Button, TextField } from "@/components/ui";
import { usePayCampaign } from "@/features/payments/api";
import { errorMessage } from "@/lib/api";
import { formatINR, paiseToRupeesInput, rupeesToPaise } from "@/lib/format";
import type { LaunchCampaign } from "@/lib/types";

const MIN_PAISE = 100;

/** The brand pays for a campaign online: what it owes by default, or up to the rest of the plan. */
export function PayAdvance({ campaign }: { campaign: LaunchCampaign }) {
  const most = campaign.payable_online_paise;
  const owed = Math.max(0, -campaign.spend.balance_paise);
  const [amount, setAmount] = useState(() => paiseToRupeesInput(owed >= MIN_PAISE ? owed : most));
  const [error, setError] = useState<string>();
  const pay = usePayCampaign(campaign.id);
  return (
    <form
      className="mt-4 rounded-2xl bg-mint p-4"
      onSubmit={(e) => {
        e.preventDefault();
        const paise = rupeesToPaise(amount) ?? 0;
        if (paise < MIN_PAISE || paise > most) {
          setError(`Enter an amount from ₹1 to ${formatINR(most)}.`);
          return;
        }
        setError(undefined);
        pay.mutate({ amount_paise: paise }, { onError: (err) => setError(errorMessage(err)) });
      }}
    >
      <div className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-start">
        <TextField
          label="Pay online"
          prefix="₹"
          inputMode="decimal"
          value={amount}
          onChange={(e) => setAmount(e.target.value)}
          error={error}
          hint={`UPI, card or net banking. Up to ${formatINR(most)}; what the campaign doesn't use comes back to you.`}
        />
        <Button type="submit" className="sm:mt-7" loading={pay.isPending}>
          Continue to payment
        </Button>
      </div>
    </form>
  );
}
