import { Stat } from "@/components/ui";
import { formatBps, formatINR, formatNumber } from "@/lib/format";
import type { Metrics } from "@/lib/types";

export const costPerBill = (m: Metrics) => (m.cost_per_bill_paise == null ? "—" : formatINR(m.cost_per_bill_paise));
export const conversion = (m: Metrics) => (m.conversion_bps == null ? "—" : formatBps(m.conversion_bps));

/** The six numbers a business owner compares campaigns and influencers by. */
export function BusinessMetricTiles({ m }: { m: Metrics }) {
  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
      <Stat
        label="Verified bills"
        value={formatNumber(m.verified_bills)}
        hint={`${formatNumber(m.pending)} pending · ${formatNumber(m.refunded)} refunded`}
      />
      <Stat label="Sales" value={formatINR(m.sales_paise)} hint="Verified bills only" />
      <Stat label="Commission owed" value={formatINR(m.commission_paise)} hint="To influencers" />
      <Stat label="NextBanyan fee" value={formatINR(m.double_fee_paise)} hint="Capped per campaign" />
      <Stat label="Cost per bill" value={costPerBill(m)} hint="Commission + fee per bill" />
      <Stat label="Conversion" value={conversion(m)} hint={`${formatNumber(m.codes_issued)} codes issued`} />
    </dl>
  );
}
