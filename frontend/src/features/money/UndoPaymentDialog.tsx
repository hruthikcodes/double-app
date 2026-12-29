import { ReasonDialog, useToast } from "@/components/ui";
import type { MoneyKind } from "@/lib/types";

import { useUndoPayment } from "./api";

export type RecordedPayment = {
  kind: MoneyKind;
  id: string;
  /** "₹500 from Café Mocha to @foodieraj" */
  what: string;
};

const AFTER: Record<MoneyKind, string> = {
  received: "The brand owes this again, and invoices it paid become unpaid.",
  returned: "The brand has this money with us again.",
  invoice: "The invoice becomes unpaid again.",
  page: "We owe the page this again.",
  creator: "The business owes the creator this again.",
};

/** For a payment someone typed wrong or that never happened. No money moves. */
export function UndoPaymentDialog({ payment, onClose }: { payment: RecordedPayment; onClose: () => void }) {
  const undo = useUndoPayment(payment.kind, payment.id);
  const toast = useToast();
  return (
    <ReasonDialog
      title="Undo this payment?"
      submitLabel="Undo payment"
      hint={payment.kind === "creator" ? "The business and the creator both see it." : payment.kind === "page" ? "The page sees it." : "The brand sees it."}
      loading={undo.isPending}
      error={undo.error}
      onClose={onClose}
      onSubmit={(reason) =>
        undo.mutate(
          { reason },
          {
            onSuccess: () => {
              toast.success("Payment undone.");
              onClose();
            },
          },
        )
      }
    >
      {payment.what}. Only for a payment that was recorded by mistake: this doesn't send any money back. {AFTER[payment.kind]}
    </ReasonDialog>
  );
}
