import { useState } from "react";
import { Link } from "react-router";
import { Bar, BarChart, CartesianGrid, Tooltip, XAxis, YAxis, type TooltipProps } from "recharts";

import { ChartFrame } from "@/components/ChartFrame";
import { Alert, Button, Card, CardHeader, Stat, StatusBadge, TextField, useToast } from "@/components/ui";
import { errorMessage } from "@/lib/api";
import { formatINR, formatNumber } from "@/lib/format";
import { planSize } from "@/lib/launchFees";
import type { DesignResult, LaunchReport, PageResult } from "@/lib/types";

import { BOOKING_STATUS_TEXT, BOOKING_TONE, bookingStatus, useCreateGroup, useLaunchBase } from "./api";

const SERIES = "#1f7a4f"; // --color-chart
const GRID = "#e4e0d5"; // --color-line
const AXIS_TEXT = "#4b6358"; // --color-muted
const HOVER_WASH = "#ddefe0"; // --color-mint
const DAY = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });
const asDay = (iso: string) => new Date(`${iso}T00:00:00Z`);

function ClicksTooltip({ active, payload }: TooltipProps<number, string>) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload as { date: string; valid_clicks: number };
  return (
    <div className="rounded-xl border border-line bg-paper px-3 py-2 text-sm shadow-lg">
      <p className="font-bold text-ink">
        {formatNumber(p.valid_clicks)} valid {p.valid_clicks === 1 ? "click" : "clicks"}
      </p>
      <p className="text-muted">{DAY.format(asDay(p.date))}</p>
    </div>
  );
}

function ClicksChart({ daily }: { daily: LaunchReport["daily"] }) {
  const total = daily.reduce((s, d) => s + d.valid_clicks, 0);
  if (total === 0) return <p className="rounded-2xl bg-cream px-4 py-6 text-center text-sm text-muted">No valid clicks yet. They show up as soon as posts go live.</p>;
  return (
    <figure>
      <ChartFrame height={200}>
        <BarChart data={daily} margin={{ top: 8, right: 4, bottom: 0, left: -12 }} barCategoryGap="20%" accessibilityLayer title="Valid clicks per day">
          <CartesianGrid vertical={false} stroke={GRID} strokeWidth={1} />
          <XAxis dataKey="date" tickFormatter={(v: string) => DAY.format(asDay(v))} tick={{ fill: AXIS_TEXT, fontSize: 12 }} tickLine={false} axisLine={{ stroke: GRID }} minTickGap={16} />
          <YAxis allowDecimals={false} tick={{ fill: AXIS_TEXT, fontSize: 12 }} tickLine={false} axisLine={false} width={40} />
          <Tooltip content={<ClicksTooltip />} cursor={{ fill: HOVER_WASH }} />
          <Bar dataKey="valid_clicks" fill={SERIES} radius={[4, 4, 0, 0]} maxBarSize={24} />
        </BarChart>
      </ChartFrame>
      <figcaption className="sr-only">Valid tracking-link clicks per day, {formatNumber(total)} in total.</figcaption>
    </figure>
  );
}

function PageRow({ p, resultLabel }: { p: PageResult; resultLabel: string }) {
  const base = useLaunchBase();
  return (
    <tr className="border-t border-line align-top">
      <td className="py-2 pr-3">
        <Link to={`${base}/bookings/${p.booking_id}`} className="font-semibold text-forest hover:underline">
          @{p.page.handle}
        </Link>
        <span className="block text-xs text-muted">{p.wave_name}</span>
      </td>
      <td className="py-2 pr-3">
        <StatusBadge status={BOOKING_TONE[p.status] ?? p.status} label={BOOKING_STATUS_TEXT[p.status]} />
      </td>
      <td className="py-2 pr-3 text-right tabular-nums">{p.views != null ? formatNumber(p.views) : "—"}</td>
      <td className="py-2 pr-3 text-right tabular-nums" title={resultLabel}>
        {formatNumber(p.results)}
      </td>
      <td className="py-2 pr-3 text-right tabular-nums">{formatINR(p.cost_paise)}</td>
      <td className="py-2 text-right tabular-nums">{p.cost_per_result_paise != null ? formatINR(p.cost_per_result_paise) : "—"}</td>
    </tr>
  );
}

function DesignRow({ d }: { d: DesignResult }) {
  const base = useLaunchBase();
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-2.5 text-sm">
      <span>
        <Link to={`${base}/bookings/${d.booking_id}`} className="font-semibold text-forest hover:underline">
          @{d.page.handle}
        </Link>{" "}
        <span className="text-muted">
          · {d.wave_name} · {d.used_by === 0 ? "not used yet" : `used by ${formatNumber(d.used_by)} ${d.used_by === 1 ? "page" : "pages"}`}
        </span>
      </span>
      <span className="flex items-center gap-3">
        <span className="font-bold tabular-nums">{formatINR(d.cost_paise)}</span>
        <StatusBadge status={BOOKING_TONE[d.status] ?? d.status} label={bookingStatus({ ...d, is_design: true }, "brand")} />
      </span>
    </li>
  );
}

export function LaunchResults({ report, canSaveGroup }: { report: LaunchReport; canSaveGroup: boolean }) {
  const createGroup = useCreateGroup();
  const toast = useToast();
  const [groupName, setGroupName] = useState(`${report.title} · best pages`.slice(0, 80));
  const label = report.result_label;
  const spent = report.spend.earned_total_paise;

  return (
    <div className="flex flex-col gap-5">
      <Card>
        <CardHeader title="Results" description="Only delivered posts and earned bonuses are charged." />
        <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="Posts live" value={`${formatNumber(report.posts_published)} / ${formatNumber(report.pages_booked)}`} hint={`${formatNumber(report.posts_pending)} still to post`} />
          <Stat
            label="Views"
            value={formatNumber(report.views)}
            hint={`${formatNumber(report.pages_reporting)} ${report.pages_reporting === 1 ? "page" : "pages"} reported · ${formatNumber(report.shares)} shares`}
          />
          <Stat
            label={label.charAt(0).toUpperCase() + label.slice(1)}
            value={formatNumber(report.results)}
            hint={report.valid_clicks && !label.includes("click") ? `${formatNumber(report.valid_clicks)} valid link clicks` : undefined}
          />
          <Stat label="Cost per result" value={report.cost_per_result_paise != null ? formatINR(report.cost_per_result_paise) : "—"} hint={report.cost_per_thousand_views_paise != null ? `${formatINR(report.cost_per_thousand_views_paise)} per 1,000 views` : undefined} />
          <Stat label="Spent so far" value={formatINR(spent)} hint={`incl. ${formatINR(report.spend.earned_fee_paise)} NextBanyan fee`} />
          <Stat label="Left of the budget" value={formatINR(report.remaining_budget_paise)} hint="After pages already booked" />
          <Stat label={report.plan.designs ? "Paid to pages and designers" : "Paid to pages"} value={formatINR(report.spend.paid_out_paise)} />
          <Stat label="Cap" value={formatINR(report.plan.total_paise)} hint={`${planSize(report.plan)} planned`} />
        </dl>
        <p className="mt-4 text-xs text-muted">{report.overlap_note}</p>
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader title="Best-performing pages" description={`Lowest cost per ${label.replace(/s$/, "")}.`} />
          {report.best_pages.length === 0 ? (
            <p className="text-sm text-muted">Pages appear here once their posts are verified.</p>
          ) : (
            <ol className="flex flex-col gap-2">
              {report.best_pages.map((p, i) => (
                <li key={p.booking_id} className="flex items-center justify-between gap-3 rounded-2xl bg-cream px-4 py-2.5">
                  <span className="min-w-0 truncate">
                    <span className="mr-2 font-extrabold text-forest">{i + 1}</span>@{p.page.handle}
                  </span>
                  <span className="shrink-0 text-right text-sm">
                    <span className="font-bold">{formatNumber(p.results)}</span> <span className="text-muted">for {formatINR(p.cost_paise)}</span>
                  </span>
                </li>
              ))}
            </ol>
          )}
          {canSaveGroup && report.best_pages.length > 0 && (
            <form
              className="mt-4 flex flex-wrap items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                createGroup.mutate(
                  { name: groupName.trim(), influencer_ids: report.best_pages.map((p) => p.page.id) },
                  {
                    onSuccess: (g) => toast.success(`Saved “${g.name}”. Invite them to your next campaign in one go.`),
                    onError: (err) => toast.error(errorMessage(err)),
                  },
                );
              }}
            >
              <TextField label="Save these pages to book again" className="min-w-52 flex-1" value={groupName} maxLength={80} onChange={(e) => setGroupName(e.target.value)} />
              <Button type="submit" variant="secondary" loading={createGroup.isPending} disabled={!groupName.trim()}>
                Save group
              </Button>
            </form>
          )}
        </Card>
        <Card>
          <CardHeader title="Valid clicks per day" />
          <ClicksChart daily={report.daily} />
        </Card>
      </div>

      {report.waves.length > 1 && (
        <Card>
          <CardHeader title="By wave" />
          <ul className="divide-y divide-line">
            {report.waves.map((w) => (
              <li key={w.wave_id} className="flex flex-wrap items-center justify-between gap-3 py-2.5 text-sm">
                <span className="font-semibold">{w.name}</span>
                <span className="text-muted">
                  {formatNumber(w.posts_published)}/{formatNumber(w.pages_booked)} posted · {formatNumber(w.views)} views · {formatNumber(w.valid_clicks)} clicks
                  {w.conversions ? ` · ${formatNumber(w.conversions)} results` : ""}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {report.designs.length > 0 && (
        <Card>
          <CardHeader title="Designs" description="Made by meme designers for this campaign's pages. The cost includes NextBanyan's fee." />
          <ul className="-my-2 divide-y divide-line">
            {report.designs.map((d) => (
              <DesignRow key={d.booking_id} d={d} />
            ))}
          </ul>
        </Card>
      )}

      <Card>
        <CardHeader title="Every page" />
        {report.pages.length === 0 ? (
          <Alert tone="info">No page has accepted yet.</Alert>
        ) : (
          <div className="-mx-5 overflow-x-auto px-5">
            <table className="w-full min-w-[40rem] text-sm">
              <thead>
                <tr className="text-left text-xs text-muted">
                  <th className="pb-2 font-semibold">Page</th>
                  <th className="pb-2 font-semibold">Status</th>
                  <th className="pb-2 text-right font-semibold">Views</th>
                  <th className="pb-2 text-right font-semibold">Results</th>
                  <th className="pb-2 text-right font-semibold">Cost</th>
                  <th className="pb-2 text-right font-semibold">Per result</th>
                </tr>
              </thead>
              <tbody>
                {report.pages.map((p) => (
                  <PageRow key={p.booking_id} p={p} resultLabel={label} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
