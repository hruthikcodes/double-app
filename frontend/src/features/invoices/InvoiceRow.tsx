import { Link } from "react-router";

import { StatusBadge } from "@/components/ui";
import { formatDate, formatINR } from "@/lib/format";
import type { InvoiceListItem } from "@/lib/types";

import { invoiceScope } from "./api";

/** One invoice in a list for the NextBanyan team. */
export function InvoiceRow({ invoice: inv }: { invoice: InvoiceListItem }) {
  return (
    <li>
      <Link to={`/admin/invoices/${inv.id}`} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 hover:bg-cream">
        <div className="min-w-0">
          <p className="font-bold">
            {inv.number} <span className="font-normal text-muted">· {inv.business_name}</span>
          </p>
          <p className="text-sm text-muted">
            {invoiceScope(inv)} · {inv.issued_at ? `issued ${formatDate(inv.issued_at)}` : `created ${formatDate(inv.created_at)}`}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span className="font-extrabold">{formatINR(inv.total_paise)}</span>
          <StatusBadge status={inv.status} />
        </div>
      </Link>
    </li>
  );
}
