import { useState } from "react";
import { Link, useParams } from "react-router";

import { Button, ConfirmDialog, QueryState, buttonClasses, useToast } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { type InvoiceAction, useInvoice, useInvoiceAction } from "@/features/invoices/api";
import { InvoiceDocument } from "@/features/invoices/InvoiceDocument";
import { errorMessage } from "@/lib/api";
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
  if (inv.status === "issued") return ["mark-paid", "void"];
  return [];
}

export default function InvoiceDetailPage() {
  const { id = "" } = useParams();
  const invoice = useInvoice(id);
  const isAdmin = useMe().data?.user.role === "admin";
  const act = useInvoiceAction();
  const toast = useToast();
  const [pending, setPending] = useState<InvoiceAction | null>(null);
  const back = isAdmin ? "/admin/invoices" : "/app/invoices";

  return (
    <QueryState query={invoice}>
      {(inv) => (
        <>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <Link to={back} className="text-sm font-semibold text-forest hover:underline">
              ← Invoices
            </Link>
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
              <a href={`/invoices/${inv.id}/print`} target="_blank" rel="noreferrer" className={buttonClasses("secondary", "sm")}>
                Print or save as PDF
              </a>
            </div>
          </div>
          <InvoiceDocument invoice={inv} />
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
            {pending && ACTIONS[pending].confirm}
          </ConfirmDialog>
        </>
      )}
    </QueryState>
  );
}
