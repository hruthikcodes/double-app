import { useState } from "react";

import { Alert, Button, Dialog, TextAreaField, TextField } from "@/components/ui";
import { useDealAction } from "@/features/deals/api";
import { errorMessage } from "@/lib/api";
import { formatINR, paiseToRupeesInput, rupeesToPaise } from "@/lib/format";
import { bpsToPercentInput, percentToBps } from "@/lib/percent";
import type { DealDetail } from "@/lib/types";

export function CounterDialog({ deal, onClose, onDone }: { deal: DealDetail; onClose: () => void; onDone: () => void }) {
  const action = useDealAction(deal.id);
  const [commission, setCommission] = useState(bpsToPercentInput(deal.commission_bps));
  const [budget, setBudget] = useState(paiseToRupeesInput(deal.budget_paise));
  const [message, setMessage] = useState("");
  const bps = percentToBps(commission);
  const budgetPaise = budget.trim() ? rupeesToPaise(budget) : null;
  const commissionError = bps == null || bps < 1 || bps > 5000 ? "Enter 0.01%–50%." : undefined;
  const budgetError =
    budget.trim() && (budgetPaise == null || budgetPaise < 100)
      ? "Enter an amount in rupees."
      : budgetPaise != null && budgetPaise > deal.campaign.budget_paise
        ? `The campaign budget is ${formatINR(deal.campaign.budget_paise)}.`
        : undefined;
  const unchanged = bps === deal.commission_bps && budgetPaise === deal.budget_paise;

  return (
    <Dialog open onClose={onClose} title="Send a counter-offer">
      <form
        noValidate
        className="mt-2 flex flex-col gap-4 text-ink"
        onSubmit={(e) => {
          e.preventDefault();
          if (commissionError || budgetError || unchanged || bps == null) return;
          action.mutate(
            {
              action: "counter",
              commission_bps: bps !== deal.commission_bps ? bps : undefined,
              budget_paise: budgetPaise !== deal.budget_paise ? budgetPaise : undefined,
              message: message.trim() || null,
            },
            { onSuccess: onDone },
          );
        }}
      >
        {action.isError && <Alert tone="error">{errorMessage(action.error)}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="Your commission"
            inputMode="decimal"
            suffix="%"
            value={commission}
            onChange={(e) => setCommission(e.target.value)}
            error={commissionError}
          />
          <TextField
            label="Budget"
            optional
            inputMode="decimal"
            prefix="₹"
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
            error={budgetError}
          />
        </div>
        <TextAreaField
          label="Message"
          optional
          placeholder="Tell them why these terms work better."
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          maxLength={1000}
        />
        {unchanged && <p className="text-sm text-muted">Change the commission or budget to send a counter-offer.</p>}
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={action.isPending} disabled={unchanged}>
            Send counter-offer
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
