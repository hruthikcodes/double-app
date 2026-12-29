import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Alert, Button, Dialog, SelectField, TextAreaField, TextField } from "@/components/ui";
import { errorMessage } from "@/lib/api";
import { formatINR, formatPeriod, paiseToRupeesInput, recentPeriods, rupeesToPaise, toISTDateInput } from "@/lib/format";
import type { InfluencerBalance } from "@/lib/types";

import { useRecordPayout } from "./api";

const today = () => toISTDateInput(new Date());

const schema = z.object({
  amount: z
    .string()
    .trim()
    .refine((v) => (rupeesToPaise(v) ?? 0) > 0, "Enter the amount in rupees, e.g. 1500 or 72.50."),
  reference: z.string().trim().min(1, "Add the UPI or bank reference so they can match it.").max(120),
  period: z.string().regex(/^\d{4}-\d{2}$/),
  paidOn: z
    .string()
    .regex(/^\d{4}-\d{2}-\d{2}$/, "Pick the date you paid.")
    .refine((d) => d <= today(), "The date can't be in the future."),
  note: z.string().trim().max(500).optional(),
});
type Values = z.infer<typeof schema>;

export function RecordPaymentDialog({
  balance,
  period,
  businessId,
  onClose,
  onDone,
}: {
  balance: InfluencerBalance;
  period: string;
  /** Whose payment it is, when the NextBanyan team records it. */
  businessId?: string;
  onClose: () => void;
  onDone: (amountPaise: number) => void;
}) {
  const record = useRecordPayout();
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      amount: balance.outstanding_paise > 0 ? paiseToRupeesInput(balance.outstanding_paise) : "",
      reference: "",
      period,
      paidOn: today(),
      note: "",
    },
  });
  const { errors } = form.formState;
  const amountPaise = rupeesToPaise(form.watch("amount") ?? "") ?? 0;

  return (
    <Dialog open onClose={onClose} title={`Record a payment to @${balance.handle}`}>
      <form
        noValidate
        className="mt-2 flex flex-col gap-4 text-ink"
        onSubmit={form.handleSubmit((v) => {
          const paise = rupeesToPaise(v.amount) ?? 0;
          record.mutate(
            {
              business_id: businessId,
              influencer_id: balance.influencer_id,
              period: v.period,
              amount_paise: paise,
              reference: v.reference,
              // Today → the server's "now"; an earlier day → midday India time on that day.
              paid_at: v.paidOn === today() ? null : `${v.paidOn}T12:00:00+05:30`,
              note: v.note || null,
            },
            { onSuccess: () => onDone(paise) },
          );
        })}
      >
        <p className="text-sm text-muted">
          {businessId ? "The business pays influencers directly." : "You pay influencers directly."} Outstanding for @{balance.handle}:{" "}
          <strong className="text-ink">{formatINR(balance.outstanding_paise)}</strong>. They'll be asked to confirm
          they received it.
        </p>
        {record.isError && <Alert tone="error">{errorMessage(record.error)}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Amount" prefix="₹" inputMode="decimal" error={errors.amount?.message} {...form.register("amount")} />
          <TextField label="Paid on" type="date" max={today()} error={errors.paidOn?.message} {...form.register("paidOn")} />
        </div>
        {amountPaise > balance.outstanding_paise && balance.outstanding_paise >= 0 && (
          <p className="-mt-2 text-sm text-warn">This is more than the outstanding balance. That's fine for an advance.</p>
        )}
        <TextField
          label="Reference"
          placeholder="UPI ref, bank UTR or “cash”"
          error={errors.reference?.message}
          {...form.register("reference")}
        />
        <SelectField label="For bills verified in" {...form.register("period")}>
          {recentPeriods(12).map((p) => (
            <option key={p} value={p}>
              {formatPeriod(p)}
            </option>
          ))}
        </SelectField>
        <TextAreaField label="Note" optional maxLength={500} {...form.register("note")} />
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={record.isPending}>
            Record payment
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
