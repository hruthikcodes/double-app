import { Link } from "react-router";

import { Card, CardHeader, PageHeader, QueryState, Tabs } from "@/components/ui";
import { useInsights } from "@/features/insights/api";
import { FigureChart } from "@/features/insights/FigureChart";
import { bucketName, comparedWithBefore, shortDay, showFigure } from "@/features/insights/text";
import { formatDate, formatINR, formatNumber } from "@/lib/format";
import type { FeatureUse, Figure, Insights, TopRow } from "@/lib/types";
import { useListParams } from "@/lib/useListParams";

const PERIODS = [
  { value: "7", label: "7 days" },
  { value: "", label: "30 days" },
  { value: "90", label: "90 days" },
  { value: "365", label: "A year" },
];
const GROUPS: { key: Figure["group"]; title: string }[] = [
  { key: "people", title: "People" },
  { key: "local", title: "Local Promotions" },
  { key: "launch", title: "Launch Campaigns" },
];

function FigureCard({ figure: f, insights: i }: { figure: Figure; insights: Insights }) {
  return (
    <Card>
      <h3 className="text-sm text-muted">{f.label}</h3>
      <p className="mt-0.5 text-2xl font-extrabold tracking-tight">{showFigure(f, f.now)}</p>
      <p className="mb-3 text-sm text-muted">{comparedWithBefore(f)}</p>
      {f.series.some((n) => n > 0) ? (
        <>
          <FigureChart figure={f} buckets={i.buckets} bucket={i.bucket} />
          <p className="mt-1 flex justify-between text-xs text-muted" aria-hidden="true">
            <span>{shortDay(i.start)}</span>
            <span>{shortDay(i.end)}</span>
          </p>
        </>
      ) : (
        <p className="rounded-2xl bg-cream px-4 py-5 text-center text-sm text-muted">Nothing in this time</p>
      )}
    </Card>
  );
}

function FiguresTable({ title, figures, insights: i }: { title: string; figures: Figure[]; insights: Insights }) {
  return (
    <details className="mt-3 text-sm">
      <summary className="cursor-pointer font-semibold text-forest">Show as a table</summary>
      <div className="mt-2 max-h-80 overflow-auto rounded-xl border border-line bg-paper" tabIndex={0} role="region" aria-label={`${title}, as a table`}>
        <table className="w-full min-w-[36rem] tabular-nums">
          <caption className="sr-only">
            {title} per {i.bucket}
          </caption>
          <thead className="sticky top-0 bg-cream text-muted">
            <tr>
              <th scope="col" className="px-3 py-2 text-left font-semibold">
                {i.bucket === "day" ? "Day" : i.bucket === "week" ? "Week" : "Month"}
              </th>
              {figures.map((f) => (
                <th key={f.key} scope="col" className="px-3 py-2 text-right font-semibold">
                  {f.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {i.buckets
              .map((start, n) => (
                <tr key={start} className="border-t border-line">
                  <th scope="row" className="whitespace-nowrap px-3 py-1.5 text-left font-normal">
                    {bucketName(start, i.bucket)}
                  </th>
                  {figures.map((f) => (
                    <td key={f.key} className="px-3 py-1.5 text-right">
                      {showFigure(f, f.series[n])}
                    </td>
                  ))}
                </tr>
              ))
              .reverse()}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function TopList({ title, rows, base, what }: { title: string; rows: TopRow[]; base: string; what: [one: string, many: string] }) {
  return (
    <Card>
      <CardHeader title={title} />
      {rows.length === 0 ? (
        <p className="text-sm text-muted">Nobody yet in this time.</p>
      ) : (
        <ol className="flex flex-col gap-2">
          {rows.map((r, n) => (
            <li key={r.id} className="flex items-baseline gap-3">
              <span className="w-4 shrink-0 text-right text-sm text-muted">{n + 1}</span>
              <Link to={`${base}/${r.id}`} className="min-w-0 flex-1 break-words font-semibold hover:underline">
                {r.name}
              </Link>
              <span className="shrink-0 text-right text-sm">
                {r.paise !== null && <span className="block font-bold">{formatINR(r.paise)}</span>}
                <span className="text-muted">
                  {formatNumber(r.count)} {r.count === 1 ? what[0] : what[1]}
                </span>
              </span>
            </li>
          ))}
        </ol>
      )}
    </Card>
  );
}

function FeaturesCard({ features }: { features: FeatureUse[] }) {
  const rows = [...features].sort((a, b) => b.now - a.now || (b.last_used_at ?? "").localeCompare(a.last_used_at ?? ""));
  return (
    <Card>
      <CardHeader title="Use of every feature" description="How often each part of NextBanyan was used, the most used first." />
      <div className="-mx-5 overflow-x-auto px-5" tabIndex={0} role="region" aria-label="Use of every feature">
        <table className="w-full min-w-[34rem] text-sm tabular-nums">
          <caption className="sr-only">Use of every feature</caption>
          <thead>
            <tr className="border-b border-line text-muted">
              <th scope="col" className="py-2 pr-3 text-left font-semibold">
                Feature
              </th>
              <th scope="col" className="px-2 py-2 text-right font-semibold">
                Times used
              </th>
              <th scope="col" className="px-2 py-2 text-right font-semibold">
                Before
              </th>
              <th scope="col" className="px-2 py-2 text-right font-semibold">
                People
              </th>
              <th scope="col" className="py-2 pl-2 text-right font-semibold">
                Last used
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((f) => (
              <tr key={f.key} className="border-b border-line last:border-0">
                <th scope="row" className="py-2 pr-3 text-left font-semibold">
                  {f.label}
                </th>
                <td className="px-2 py-2 text-right font-bold">{formatNumber(f.now)}</td>
                <td className="px-2 py-2 text-right text-muted">{formatNumber(f.before)}</td>
                <td className="px-2 py-2 text-right">{formatNumber(f.people)}</td>
                <td className="whitespace-nowrap py-2 pl-2 text-right text-muted">{f.last_used_at ? formatDate(f.last_used_at) : "Never"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

export default function AdminInsightsPage() {
  const { get, set } = useListParams();
  const period = PERIODS.some((p) => p.value === get("days")) ? get("days") : "";
  const insights = useInsights(Number(period || 30));
  return (
    <>
      <PageHeader title="Insights" description="How NextBanyan is doing, and how much each feature is used." />
      <div className="mb-5">
        <Tabs label="Period" tabs={PERIODS} value={period} onChange={(value) => set({ days: value })} />
      </div>
      <QueryState query={insights}>
        {(i) => (
          <div className="flex flex-col gap-8">
            <p className="-mb-4 text-sm text-muted">
              {formatDate(i.start)} to {formatDate(i.end)}, compared with the {i.days} days before.
            </p>
            {GROUPS.map((g) => {
              const figures = i.figures.filter((f) => f.group === g.key);
              return (
                <section key={g.key}>
                  <h2 className="mb-3 text-lg font-bold">{g.title}</h2>
                  <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                    {figures.map((f) => (
                      <FigureCard key={f.key} figure={f} insights={i} />
                    ))}
                  </div>
                  <FiguresTable title={g.title} figures={figures} insights={i} />
                </section>
              );
            })}
            <section>
              <h2 className="mb-3 text-lg font-bold">Who does best</h2>
              <div className="grid gap-4 lg:grid-cols-3">
                <TopList title="Businesses, by sales" rows={i.top_businesses} base="/admin/businesses" what={["bill", "bills"]} />
                <TopList title="Creators, by sales" rows={i.top_creators} base="/admin/verification" what={["bill", "bills"]} />
                <TopList title="Pages, by clicks" rows={i.top_pages} base="/admin/verification" what={["click", "clicks"]} />
              </div>
            </section>
            <FeaturesCard features={i.features} />
          </div>
        )}
      </QueryState>
    </>
  );
}
