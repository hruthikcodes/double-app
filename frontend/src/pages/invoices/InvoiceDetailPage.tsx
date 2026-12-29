import { useState } from "react";
import { Link, useParams } from "react-router";

import { Alert, Button, ConfirmDialog, QueryState, buttonClasses, useToast } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { type InvoiceAction, useInvoice, useInvoiceAction } from "@/features/invoices/api";
import { InvoiceDocument } from "@/features/invoices/InvoiceDocument";
import { UndoPaymentDialog } from "@/features/money/UndoPaymentDialog";
import { usePayInvoice } from "@/features/payments/api";
import { errorMessage } from "@/lib/api";
import { formatINR } from "@/lib/format";
import type { Invoice } from "@/lib/types";

const ACTIONS: Record<InvoiceAction, { label: string; confirm: string; done: string; danger?: boolean }> = {
  issue: {
    label: "Issue invoice",
    confirm: "Issue this invoice? It gets the next sequential number and the business is notified.",
    done: "Invoice issued.",
  },
  "mark-paid": { label: "Mark paid", confirm: "Mark this invoice as paid?", done: "Marked as paid." },
  void: {
    label: "Void",
    confirm: "Void this invoice? Its bills become available to invoice again. The number is kept for the record.",
    done: "Invoice voided.",
    danger: true,
  },
};

function actionsFor(inv: Invoice): InvoiceAction[] {
  if (inv.status === "draft") return ["issue", "void"];
  // Launch campaign invoices are paid from the payments recorded on the campaign.
  if (inv.kind === "launch") return inv.status === "void" ? [] : ["void"];
  if (inv.status === "issued") return ["mark-paid", "void"];
  return [];
}

function confirmText(inv: Invoice, action: InvoiceAction): string {
  if (inv.kind === "launch" && action === "void")
    return "Void this invoice? Its posts and bonuses can then go on a new one, and payments stay on the campaign. The number is kept for the record.";
  return ACTIONS[action].confirm;
}

function PayInvoice({ invoice }: { invoice: Invoice }) {
  const pay = usePayInvoice(invoice.id);
  const toast = useToast();
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl bg-mint p-4">
      <div>
        <p className="font-bold">{formatINR(invoice.amount_due_paise)} to pay</p>
        <p className="text-sm text-muted">By UPI, card or net banking. The invoice is marked paid by itself.</p>
      </div>
      <Button loading={pay.isPending} onClick={() => pay.mutate(undefined, { onError: (err) => toast.error(errorMessage(err)) })}>
        Pay online
      </Button>
    </div>
  );
}

export default function InvoiceDetailPage() {
  const { id = "" } = useParams();
  const invoice = useInvoice(id);
  const isAdmin = useMe().data?.user.role === "admin";
  const act = useInvoiceAction();
  const toast = useToast();
  const [pending, setPending] = useState<InvoiceAction | null>(null);
  const [undoing, setUndoing] = useState(false);
  const back = isAdmin ? "/admin/invoices" : "/app/invoices";

  return (
    <QueryState query={invoice}>
      {(inv) => (
        <>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm font-semibold text-forest">
              <Link to={back} className="hover:underline">
                ← Invoices
              </Link>
              {isAdmin && (
                <Link to={`/admin/businesses/${inv.business_id}?tab=money`} className="hover:underline">
                  Open {inv.business_name}
                </Link>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              {isAdmin &&
                actionsFor(inv).map((a) => (
                  <Button
                    key={a}
                    size="sm"
                    variant={ACTIONS[a].danger ? "danger" : "primary"}
                    onClick={() => setPending(a)}
                  >
                    {ACTIONS[a].label}
                  </Button>
                ))}
              {/* A launch campaign's payments are undone on the campaign. */}
              {isAdmin && inv.status === "paid" && inv.kind !== "launch" && (
                <Button size="sm" variant="ghost" onClick={() => setUndoing(true)}>
                  Undo payment
                </Button>
              )}
              <a href={`/invoices/${inv.id}/print`} target="_blank" rel="noreferrer" className={buttonClasses("secondary", "sm")}>
                Print or save as PDF
              </a>
            </div>
          </div>
          {!isAdmin && inv.can_pay_online && <PayInvoice invoice={inv} />}
          {inv.kind === "launch" && inv.status === "issued" && (isAdmin || !inv.can_pay_online) && (
            <div className="mb-4">
              <Alert tone="info" title={`${formatINR(inv.amount_due_paise)} still to pay`}>
                {isAdmin
                  ? "Record the brand's payment on the campaign. This invoice is marked paid by itself once the payments cover it."
                  : "Pay NextBanyan by bank transfer or UPI and quote the invoice number. It's marked paid once the money arrives."}{" "}
                <Link to={`${isAdmin ? "/admin" : "/app"}/launch/${inv.launch_campaign_id}`} className="font-semibold underline">
                  Open the campaign
                </Link>
              </Alert>
            </div>
          )}
          <InvoiceDocument invoice={inv} />
          {undoing && (
            <UndoPaymentDialog
              payment={{ kind: "invoice", id: inv.id, what: `${formatINR(inv.total_paise)} from ${inv.business_name} for invoice ${inv.number}` }}
              onClose={() => setUndoing(false)}
            />
          )}
          <ConfirmDialog
            open={pending != null}
            title={pending ? `${ACTIONS[pending].label}?` : ""}
            confirmLabel={pending ? ACTIONS[pending].label : "Confirm"}
            danger={pending ? ACTIONS[pending].danger : false}
            loading={act.isPending}
            onCancel={() => setPending(null)}
            onConfirm={() =>
              pending &&
              act.mutate(
                { id: inv.id, action: pending },
                {
                  onSuccess: () => toast.success(ACTIONS[pending].done),
                  onError: (err) => toast.error(errorMessage(err)),
                  onSettled: () => setPending(null),
                },
              )
            }
          >
            {pending && confirmText(inv, pending)}
          </ConfirmDialog>
        </>
      )}
    </QueryState>
  );
}
