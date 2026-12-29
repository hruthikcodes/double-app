/**
 * Verified bills per day, last 30 days. One series → one colour, no legend; the card title says
 * what is plotted. Bars: ≤24px, 4px rounded data-end, hairline solid grid, per-bar tooltip
 * (value first), keyboard-accessible, with a table view underneath.
 */
import { Bar, BarChart, CartesianGrid, Tooltip, XAxis, YAxis, type TooltipProps } from "recharts";

import { ChartFrame } from "@/components/ChartFrame";
import { formatINR, formatNumber } from "@/lib/format";
import type { DailyPoint } from "@/lib/types";

// Mirrors the theme tokens in styles/index.css (SVG attributes need concrete colours).
const SERIES = "#1f7a4f"; // --color-chart (validated: lightness band, chroma, 3:1 on white)
const SERIES_ACTIVE = "#2b8a5e";
const GRID = "#e4e0d5"; // --color-line
const AXIS_TEXT = "#4b6358"; // --color-muted
const HOVER_WASH = "#ddefe0"; // --color-mint

const DAY = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });
const LONG_DAY = new Intl.DateTimeFormat("en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
/** API dates are India-time calendar days ("2026-12-10"); format them as-is. */
const asDay = (iso: string) => new Date(`${iso}T00:00:00Z`);
const bills = (n: number) => `${formatNumber(n)} verified ${n === 1 ? "bill" : "bills"}`;

function DayTooltip({ active, payload }: TooltipProps<number, string>) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload as DailyPoint;
  return (
    <div className="rounded-xl border border-line bg-paper px-3 py-2 text-sm shadow-lg">
      <p className="font-bold text-ink">{bills(point.verified_bills)}</p>
      <p className="text-muted">
        {formatINR(point.sales_paise)} sales · {LONG_DAY.format(asDay(point.date))}
      </p>
    </div>
  );
}

export default function DailyChart({ data }: { data: DailyPoint[] }) {
  const total = data.reduce((sum, d) => sum + d.verified_bills, 0);
  if (total === 0) {
    return (
      <p className="rounded-2xl bg-cream px-4 py-6 text-center text-sm text-muted">
        No verified bills in the last 30 days yet. Bills are verified once their refund window has passed.
      </p>
    );
  }
  const best = data.reduce((a, b) => (b.verified_bills > a.verified_bills ? b : a));
  return (
    <figure>
      <figcaption className="mb-3 text-sm text-muted">
        {bills(total)} in the last 30 days · busiest day {DAY.format(asDay(best.date))} ({formatNumber(best.verified_bills)})
      </figcaption>
      <ChartFrame height={232}>
        <BarChart
          data={data}
          margin={{ top: 8, right: 4, bottom: 0, left: -12 }}
          barCategoryGap="20%"
          accessibilityLayer
          title="Verified bills per day, last 30 days"
        >
          <CartesianGrid vertical={false} stroke={GRID} strokeWidth={1} />
          <XAxis
            dataKey="date"
            tickFormatter={(d: string) => DAY.format(asDay(d))}
            tick={{ fill: AXIS_TEXT, fontSize: 12 }}
            tickLine={false}
            axisLine={{ stroke: GRID }}
            interval="preserveStartEnd"
            minTickGap={28}
          />
          <YAxis
            allowDecimals={false}
            tick={{ fill: AXIS_TEXT, fontSize: 12 }}
            tickLine={false}
            axisLine={false}
            width={44}
          />
          <Tooltip content={<DayTooltip />} cursor={{ fill: HOVER_WASH, opacity: 0.6 }} />
          <Bar
            dataKey="verified_bills"
            name="Verified bills"
            fill={SERIES}
            activeBar={{ fill: SERIES_ACTIVE }}
            radius={[4, 4, 0, 0]}
            maxBarSize={24}
            isAnimationActive={false}
          />
        </BarChart>
      </ChartFrame>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer font-semibold text-forest">Show as a table</summary>
        <div className="mt-2 max-h-64 overflow-y-auto rounded-xl border border-line" tabIndex={0} role="region" aria-label="Verified bills per day, as a table">
          <table className="w-full tabular-nums">
            <caption className="sr-only">Verified bills and sales per day, last 30 days</caption>
            <thead className="sticky top-0 bg-cream text-left text-muted">
              <tr>
                <th scope="col" className="px-3 py-2 font-semibold">Day</th>
                <th scope="col" className="px-3 py-2 text-right font-semibold">Verified bills</th>
                <th scope="col" className="px-3 py-2 text-right font-semibold">Sales</th>
              </tr>
            </thead>
            <tbody>
              {[...data].reverse().map((d) => (
                <tr key={d.date} className="border-t border-line">
                  <th scope="row" className="px-3 py-1.5 text-left font-normal">{LONG_DAY.format(asDay(d.date))}</th>
                  <td className="px-3 py-1.5 text-right">{formatNumber(d.verified_bills)}</td>
                  <td className="px-3 py-1.5 text-right">{formatINR(d.sales_paise)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
