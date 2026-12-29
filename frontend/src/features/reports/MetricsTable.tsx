import clsx from "clsx";
import type { ReactNode } from "react";

import { formatINR, formatNumber } from "@/lib/format";
import type { Metrics } from "@/lib/types";

import { conversion, costPerBill } from "./MetricTiles";

export type MetricsRow = {
  id: string;
  title: ReactNode;
  subtitle?: ReactNode;
  badge?: ReactNode;
  highlight?: boolean;
  metrics: Metrics;
};

function Pair({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="font-semibold">{value}</dd>
    </div>
  );
}

/** Cards on phones, a table from 640px up. Numbers in the table align (tabular figures). */
export function MetricsTable({ rows, nameHeader, caption }: { rows: MetricsRow[]; nameHeader: string; caption: string }) {
  return (
    <>
      <ul className="flex flex-col gap-3 sm:hidden">
        {rows.map((r) => (
          <li key={r.id} className={clsx("rounded-2xl px-4 py-3", r.highlight ? "bg-lime-soft" : "bg-cream")}>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="break-words font-bold">{r.title}</p>
                {r.subtitle && <p className="text-sm text-muted">{r.subtitle}</p>}
              </div>
              {r.badge}
            </div>
            <dl className="mt-2 grid grid-cols-3 gap-x-3 gap-y-2 text-sm">
              <Pair label="Verified bills" value={formatNumber(r.metrics.verified_bills)} />
              <Pair label="Sales" value={formatINR(r.metrics.sales_paise)} />
              <Pair label="Cost per bill" value={costPerBill(r.metrics)} />
              <Pair label="Codes" value={formatNumber(r.metrics.codes_issued)} />
              <Pair label="Commission" value={formatINR(r.metrics.commission_paise)} />
              <Pair label="Conversion" value={conversion(r.metrics)} />
            </dl>
          </li>
        ))}
      </ul>
      <div className="hidden overflow-x-auto sm:block" tabIndex={0} role="region" aria-label={caption}>
        <table className="w-full min-w-[46rem] text-sm">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr className="border-b border-line text-left text-muted">
              <th scope="col" className="py-2 pr-3 font-semibold">{nameHeader}</th>
              <th scope="col" className="px-2 py-2 text-right font-semibold">Codes</th>
              <th scope="col" className="px-2 py-2 text-right font-semibold">Verified bills</th>
              <th scope="col" className="px-2 py-2 text-right font-semibold">Sales</th>
              <th scope="col" className="px-2 py-2 text-right font-semibold">Commission</th>
              <th scope="col" className="px-2 py-2 text-right font-semibold">NextBanyan fee</th>
              <th scope="col" className="px-2 py-2 text-right font-semibold">Cost per bill</th>
              <th scope="col" className="py-2 pl-2 text-right font-semibold">Conversion</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {rows.map((r) => (
              <tr key={r.id} className={clsx("border-b border-line last:border-0", r.highlight && "bg-lime-soft")}>
                <th scope="row" className="py-2.5 pr-3 text-left font-normal">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="font-bold">{r.title}</span>
                    {r.badge}
                  </span>
                  {r.subtitle && <span className="block text-xs text-muted">{r.subtitle}</span>}
                </th>
                <td className="px-2 py-2.5 text-right">{formatNumber(r.metrics.codes_issued)}</td>
                <td className="px-2 py-2.5 text-right">{formatNumber(r.metrics.verified_bills)}</td>
                <td className="px-2 py-2.5 text-right">{formatINR(r.metrics.sales_paise)}</td>
                <td className="px-2 py-2.5 text-right">{formatINR(r.metrics.commission_paise)}</td>
                <td className="px-2 py-2.5 text-right">{formatINR(r.metrics.double_fee_paise)}</td>
                <td className="px-2 py-2.5 text-right font-semibold">{costPerBill(r.metrics)}</td>
                <td className="py-2.5 pl-2 text-right">{conversion(r.metrics)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
