import { useState } from "react";
import { Link } from "react-router";

import { Card, EmptyState, PageHeader, Pager, QueryState, StatusBadge } from "@/components/ui";
import { useMyInvoices } from "@/features/invoices/api";
import { formatDate, formatINR, formatPeriod } from "@/lib/format";

/** A business owner's invoices from NextBanyan (drafts stay hidden until issued). */
export default function InvoicesPage() {
  const [page, setPage] = useState(1);
  const invoices = useMyInvoices(page);
  return (
    <>
      <PageHeader
        eyebrow="Billing"
        title="Invoices from NextBanyan"
        description="NextBanyan's fee: ₹30 per verified bill, capped per campaign. Influencer commission is paid by you directly."
      />
      <Card>
        <QueryState query={invoices}>
          {(data) =>
            data.items.length === 0 ? (
              <EmptyState title="No invoices yet" description="NextBanyan invoices you monthly for verified bills." />
            ) : (
              <>
                <ul className="-mx-5 divide-y divide-line sm:-mx-6">
                  {data.items.map((inv) => (
                    <li key={inv.id}>
                      <Link
                        to={`/app/invoices/${inv.id}`}
                        className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 hover:bg-cream sm:px-6"
                      >
                        <div>
                          <p className="font-bold">{inv.number}</p>
                          <p className="text-sm text-muted">
                            {inv.period ? formatPeriod(inv.period) : "Campaign invoice"} · issued {formatDate(inv.issued_at)}
                          </p>
                        </div>
                        <div className="flex items-center gap-3">
                          <span className="font-extrabold">{formatINR(inv.total_paise)}</span>
                          <StatusBadge status={inv.status} />
                        </div>
                      </Link>
                    </li>
                  ))}
                </ul>
                <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
              </>
            )
          }
        </QueryState>
      </Card>
    </>
  );
}
