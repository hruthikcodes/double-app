import { Logo } from "@/components/Logo";
import { StatusBadge } from "@/components/ui";
import { formatBps, formatDate, formatINR, formatNumber, formatPeriod } from "@/lib/format";
import type { Invoice } from "@/lib/types";

function Row({ label, value, strong }: { label: string; value: string; strong?: boolean }) {
  return (
    <div className={strong ? "mt-2 flex justify-between border-t-2 border-ink pt-2 text-lg font-extrabold" : "flex justify-between py-1"}>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}

/** NextBanyan's invoice, styled like the brand receipt. Prints cleanly on A4. */
export function InvoiceDocument({ invoice }: { invoice: Invoice }) {
  const scope = invoice.period ? formatPeriod(invoice.period) : "Single campaign";
  return (
    <article className="rounded-[var(--radius-card)] bg-paper p-5 shadow-card ring-1 ring-line sm:p-10 print:rounded-none print:p-0 print:shadow-none print:ring-0">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Logo className="h-8" />
          <p className="mt-2 text-xs text-muted">Local influencer offers, verified sales</p>
        </div>
        <div className="text-right">
          <p className="text-xs font-bold uppercase tracking-widest text-muted">Invoice</p>
          <p className="text-xl font-extrabold tracking-tight">{invoice.number}</p>
          <div className="mt-1">
            <StatusBadge status={invoice.status} />
          </div>
        </div>
      </header>

      <section className="mt-8 grid gap-6 sm:grid-cols-2">
        <div>
          <p className="text-xs font-bold uppercase tracking-widest text-muted">Billed to</p>
          <p className="mt-1 text-lg font-bold">{invoice.business_name}</p>
          {invoice.business_gstin && <p className="text-sm">GSTIN {invoice.business_gstin}</p>}
        </div>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm sm:justify-self-end">
          <dt className="text-muted">Period</dt>
          <dd className="text-right font-semibold">{scope}</dd>
          <dt className="text-muted">Issued</dt>
          <dd className="text-right font-semibold">{invoice.issued_at ? formatDate(invoice.issued_at) : "Not issued yet"}</dd>
          {invoice.paid_at && (
            <>
              <dt className="text-muted">Paid</dt>
              <dd className="text-right font-semibold">{formatDate(invoice.paid_at)}</dd>
            </>
          )}
          {invoice.voided_at && (
            <>
              <dt className="text-muted">Voided</dt>
              <dd className="text-right font-semibold">{formatDate(invoice.voided_at)}</dd>
            </>
          )}
        </dl>
      </section>

      <table className="mt-8 w-full text-sm">
        <caption className="sr-only">NextBanyan fees per campaign</caption>
        <thead>
          <tr className="border-b-2 border-ink text-left">
            <th scope="col" className="py-2 pr-2 font-bold">Campaign</th>
            <th scope="col" className="px-2 py-2 text-right font-bold">Bills</th>
            <th scope="col" className="px-2 py-2 text-right font-bold">Per bill</th>
            <th scope="col" className="py-2 pl-2 text-right font-bold">Amount</th>
          </tr>
        </thead>
        <tbody className="tabular-nums">
          {invoice.line_items.map((line) => (
            <tr key={line.campaign_id} className="border-b border-dashed border-line">
              <th scope="row" className="py-3 pr-2 text-left font-semibold">
                {line.campaign_title}
                {line.capped && <span className="block text-xs font-normal text-muted">Campaign fee cap reached</span>}
              </th>
              <td className="px-2 py-3 text-right">{formatNumber(line.verified_bills)}</td>
              <td className="px-2 py-3 text-right">{formatINR(line.fee_per_bill_paise)}</td>
              <td className="py-3 pl-2 text-right font-semibold">{formatINR(line.amount_paise)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <dl className="ml-auto mt-4 w-full max-w-xs text-sm tabular-nums">
        <Row label="Subtotal" value={formatINR(invoice.subtotal_paise)} />
        <Row label={`Tax (${formatBps(invoice.tax_bps)})`} value={formatINR(invoice.tax_paise)} />
        <Row label="Total" value={formatINR(invoice.total_paise)} strong />
      </dl>

      <footer className="mt-10 space-y-2 border-t border-dashed border-line pt-4 text-xs text-muted">
        <p>
          NextBanyan charges only for verified bills: bills past their refund window that weren't refunded or rejected.
          Influencer commission is paid by you directly to each influencer and is not part of this invoice.
        </p>
        <p>{invoice.tax_note}</p>
        {invoice.notes && <p>Note: {invoice.notes}</p>}
        <p>Please quote {invoice.number} with your payment.</p>
      </footer>
    </article>
  );
}
