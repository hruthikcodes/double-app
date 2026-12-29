import clsx from "clsx";

import { formatBps, formatINR, formatNumber } from "@/lib/format";
import type { PlanTotals } from "@/lib/launchFees";

/**
 * "Base fees for delivery / Bonuses up to / NextBanyan fee · 20% of cap / Cap before tax" — the money
 * box from the LocalPulse brief, with the budget check underneath.
 */
export function PlanSummary({
  plan,
  feeBps,
  budgetPaise,
  taxBps = 0,
  className,
}: {
  plan: PlanTotals;
  feeBps: number;
  budgetPaise?: number | null;
  taxBps?: number;
  className?: string;
}) {
  const over = budgetPaise != null && plan.total_paise > budgetPaise;
  return (
    <div className={clsx("rounded-2xl bg-mint/60 p-4", className)}>
      <dl className="flex flex-col gap-2 text-sm">
        <div className="flex justify-between gap-3">
          <dt className="text-muted">
            Base fees for delivery <span className="text-xs">({formatNumber(plan.pages)} pages)</span>
          </dt>
          <dd className="font-bold tabular-nums">{formatINR(plan.base_paise)}</dd>
        </div>
        {plan.designs > 0 && (
          <div className="flex justify-between gap-3">
            <dt className="text-muted">
              Meme designers <span className="text-xs">({formatNumber(plan.designs)} {plan.designs === 1 ? "design" : "designs"})</span>
            </dt>
            <dd className="font-bold tabular-nums">{formatINR(plan.design_paise)}</dd>
          </div>
        )}
        <div className="flex justify-between gap-3">
          <dt className="text-muted">Bonuses, if every page earns one</dt>
          <dd className="font-bold tabular-nums">{formatINR(plan.bonus_paise)}</dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-muted">NextBanyan fee · {formatBps(feeBps)} of the total</dt>
          <dd className="font-bold tabular-nums">{formatINR(plan.fee_paise)}</dd>
        </div>
        <div className="mt-1 flex items-baseline justify-between gap-3 border-t border-forest/15 pt-3">
          <dt className="font-bold">Cap before tax</dt>
          <dd className="text-2xl font-extrabold tabular-nums text-forest">{formatINR(plan.total_paise)}</dd>
        </div>
      </dl>
      {budgetPaise != null && (
        <p className={clsx("mt-2 text-sm", over ? "font-semibold text-danger" : "text-muted")}>
          {over
            ? `${formatINR(plan.total_paise - budgetPaise)} over your ${formatINR(budgetPaise)} budget.`
            : `${formatINR(budgetPaise - plan.total_paise)} of your ${formatINR(budgetPaise)} budget left.`}
        </p>
      )}
      <p className="mt-2 text-xs text-muted">
        The cap is the most you can pay. You're charged only for posts that are delivered{plan.designs > 0 ? ", designs you approve" : ""} and
        bonuses that are earned, plus NextBanyan's fee on those.{taxBps > 0 && ` Tax (${formatBps(taxBps)}) is added on the invoice.`}
      </p>
    </div>
  );
}
