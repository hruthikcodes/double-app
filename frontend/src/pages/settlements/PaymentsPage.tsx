import { useState } from "react";

import { Card, CardHeader, EmptyState, PageHeader, Pager, QueryState, SelectField, useToast, Button } from "@/components/ui";
import { usePayouts, useStatement } from "@/features/settlements/api";
import { PayoutList } from "@/features/settlements/PayoutList";
import { RecordPaymentDialog } from "@/features/settlements/RecordPaymentDialog";
import { currentPeriod, formatINR, formatNumber, formatPeriod, recentPeriods } from "@/lib/format";
import type { InfluencerBalance, Statement } from "@/lib/types";

function Balances({ statement, onPay }: { statement: Statement; onPay: (b: InfluencerBalance) => void }) {
  if (statement.balances.length === 0) {
    return (
      <EmptyState
        title="Nothing owed yet"
        description="Commission becomes payable once a bill is verified (after its refund window)."
      />
    );
  }
  return (
    <ul className="-mx-5 divide-y divide-line sm:-mx-6">
      {statement.balances.map((b) => (
        <li key={b.influencer_id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 sm:px-6">
          <div className="min-w-0">
            <p className="font-bold">
              @{b.handle} <span className="font-normal text-muted">{b.display_name}</span>
            </p>
            <p className="text-sm text-muted">
              Earned {formatINR(b.earned_paise)} · paid {formatINR(b.paid_paise)}
              {b.paid_paise > b.confirmed_paise && ` (${formatINR(b.paid_paise - b.confirmed_paise)} not yet confirmed)`}
            </p>
          </div>
          <div className="flex items-center gap-3">
            <p className="text-right">
              <span className="block text-xs text-muted">Outstanding</span>
              <span className={b.outstanding_paise > 0 ? "font-extrabold" : "font-bold text-muted"}>{formatINR(b.outstanding_paise)}</span>
            </p>
            <Button size="sm" variant={b.outstanding_paise > 0 ? "primary" : "secondary"} onClick={() => onPay(b)}>
              Record payment
            </Button>
          </div>
        </li>
      ))}
    </ul>
  );
}

function StatementTable({ statement }: { statement: Statement }) {
  if (statement.rows.length === 0) {
    return <p className="text-sm text-muted">No bills were verified in {formatPeriod(statement.period)}.</p>;
  }
  return (
    <div className="-mx-5 overflow-x-auto px-5 sm:-mx-6 sm:px-6" tabIndex={0} role="region" aria-label={`Statement for ${formatPeriod(statement.period)}`}>
      <table className="w-full min-w-[32rem] text-sm">
        <caption className="sr-only">Statement for {formatPeriod(statement.period)}</caption>
        <thead>
          <tr className="border-b border-line text-left text-muted">
            <th scope="col" className="py-2 pr-3 font-semibold">Influencer</th>
            <th scope="col" className="px-2 py-2 text-right font-semibold">Verified bills</th>
            <th scope="col" className="px-2 py-2 text-right font-semibold">Sales</th>
            <th scope="col" className="px-2 py-2 text-right font-semibold">Commission owed</th>
            <th scope="col" className="py-2 pl-2 text-right font-semibold">Paid for this month</th>
          </tr>
        </thead>
        <tbody className="tabular-nums">
          {statement.rows.map((r) => (
            <tr key={r.influencer_id} className="border-b border-line">
              <th scope="row" className="py-2.5 pr-3 text-left font-bold">@{r.handle}</th>
              <td className="px-2 py-2.5 text-right">{formatNumber(r.verified_bills)}</td>
              <td className="px-2 py-2.5 text-right">{formatINR(r.sales_paise)}</td>
              <td className="px-2 py-2.5 text-right">{formatINR(r.commission_paise)}</td>
              <td className="py-2.5 pl-2 text-right">{formatINR(r.paid_for_period_paise)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot className="tabular-nums">
          <tr className="font-extrabold">
            <th scope="row" className="py-2.5 pr-3 text-left">Total</th>
            <td className="px-2 py-2.5 text-right">{formatNumber(statement.verified_bills)}</td>
            <td className="px-2 py-2.5 text-right">{formatINR(statement.sales_paise)}</td>
            <td className="px-2 py-2.5 text-right">{formatINR(statement.commission_paise)}</td>
            <td className="py-2.5 pl-2 text-right">{formatINR(statement.paid_for_period_paise)}</td>
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

export default function PaymentsPage() {
  const [period, setPeriod] = useState(currentPeriod());
  const [page, setPage] = useState(1);
  const [paying, setPaying] = useState<InfluencerBalance | null>(null);
  const statement = useStatement(period);
  const payouts = usePayouts({ page });
  const toast = useToast();

  return (
    <>
      <PageHeader
        eyebrow="Settlements"
        title="Payments to influencers"
        description="You pay influencers directly (UPI, bank transfer or cash). Record each payment here so you both see the same balance."
      />
      <div className="flex flex-col gap-5">
        <Card>
          <CardHeader title="Balances" description="Commission on verified bills, minus the payments you've recorded." />
          <QueryState query={statement}>{(s) => <Balances statement={s} onPay={setPaying} />}</QueryState>
        </Card>
        <Card>
          <CardHeader title="Monthly statement" description="Bills count in the month they were verified (India time)." />
          <SelectField label="Month" className="mb-4 max-w-xs" value={period} onChange={(e) => setPeriod(e.target.value)}>
            {recentPeriods(12).map((p) => (
              <option key={p} value={p}>
                {formatPeriod(p)}
              </option>
            ))}
          </SelectField>
          <QueryState query={statement}>{(s) => <StatementTable statement={s} />}</QueryState>
        </Card>
        <Card>
          <CardHeader title="Payment history" />
          <QueryState query={payouts}>
            {(data) =>
              data.items.length === 0 ? (
                <p className="text-sm text-muted">No payments recorded yet.</p>
              ) : (
                <>
                  <PayoutList payouts={data.items} perspective="business" />
                  <Pager page={data.page} pageSize={data.page_size} total={data.total} onChange={setPage} />
                </>
              )
            }
          </QueryState>
        </Card>
      </div>
      {paying && (
        <RecordPaymentDialog
          balance={paying}
          period={period}
          onClose={() => setPaying(null)}
          onDone={(paise) => {
            toast.success(`Recorded ${formatINR(paise)} to @${paying.handle}. They'll be asked to confirm.`);
            setPaying(null);
          }}
        />
      )}
    </>
  );
}
