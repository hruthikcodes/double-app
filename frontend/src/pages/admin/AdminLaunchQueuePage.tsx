import clsx from "clsx";
import type { ReactNode } from "react";
import { Link } from "react-router";

import { ButtonLink, Card, CardHeader, PageHeader, QueryState } from "@/components/ui";
import { useLaunchQueue } from "@/features/launch/api";
import { formatDateTime, formatINR } from "@/lib/format";
import type { QueueItem } from "@/lib/types";

function Section({ title, description, items, render, empty }: { title: string; description: string; items: QueueItem[]; render: (q: QueueItem) => ReactNode; empty: string }) {
  return (
    <Card>
      <CardHeader title={`${title}${items.length ? ` (${items.length})` : ""}`} description={description} />
      {items.length === 0 ? (
        <p className="text-sm text-muted">{empty}</p>
      ) : (
        <ul className="-my-2 divide-y divide-line">
          {items.map((q) => (
            <li key={`${q.booking_id}-${q.kind ?? ""}`}>
              <Link to={`/admin/launch/bookings/${q.booking_id}`} className="flex flex-wrap items-center justify-between gap-3 py-2.5 hover:bg-cream">
                <div className="min-w-0">
                  <p className="font-semibold">
                    @{q.handle} <span className="font-normal text-muted">· {q.campaign_title}</span>
                  </p>
                  <p className="truncate text-xs text-muted">
                    {q.business_name} · {q.wave_name}
                  </p>
                </div>
                <div className="text-right text-sm">{render(q)}</div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export default function AdminLaunchQueuePage() {
  const queue = useLaunchQueue();
  const now = Date.now();
  return (
    <>
      <PageHeader
        eyebrow="Launch Campaigns"
        title="Launch queue"
        description="Everything waiting on the NextBanyan team. Fees are promised within 48 hours of verifying a post or approving a design."
        action={
          <ButtonLink to="/admin/launch" variant="secondary">
            All launch campaigns
          </ButtonLink>
        }
      />
      <QueryState query={queue}>
        {(q) => (
          <div className="grid gap-5 lg:grid-cols-2">
            <Section
              title="Payouts due"
              description="Pay by UPI or bank, then record the reference."
              items={q.payouts_due}
              empty="Everyone is paid."
              render={(i) => (
                <>
                  <span className="block font-bold">
                    {formatINR(i.amount_paise)} {i.is_design ? "design fee" : i.kind}
                  </span>
                  <span className={clsx("block text-xs", i.due_at && new Date(i.due_at).getTime() < now ? "font-semibold text-danger" : "text-muted")}>
                    {i.due_at ? `due ${formatDateTime(i.due_at)}` : ""}
                    {i.note ? ` · ${i.note}` : " · no UPI ID"}
                  </span>
                </>
              )}
            />
            <Section
              title="Posts to verify"
              description="Check the post is live, matches the approved draft and is labelled as an ad."
              items={q.posts_to_verify}
              empty="No posts waiting."
              render={(i) => <span className="text-xs text-muted">posted {formatDateTime(i.due_at)}</span>}
            />
            <Section
              title="Insights to confirm"
              description="Compare the numbers with the screenshot."
              items={q.metrics_to_confirm}
              empty="Nothing to confirm."
              render={(i) => <span className="text-xs text-muted">sent {formatDateTime(i.due_at)}</span>}
            />
            <Section
              title="Bonuses held"
              description="Unusual click patterns. Decide before paying."
              items={q.bonuses_to_decide}
              empty="No held bonuses."
              render={(i) => (
                <>
                  <span className="block font-bold">{formatINR(i.amount_paise)}</span>
                  <span className="block text-xs text-muted">{i.note?.replace(/_/g, " ")}</span>
                </>
              )}
            />
            <Section
              title="Disputes"
              description="Talk to both sides, then resolve."
              items={q.disputes}
              empty="No open disputes."
              render={(i) => <span className="line-clamp-2 max-w-60 text-xs text-muted">{i.note}</span>}
            />
            <Section
              title="Drafts and designs waiting"
              description="Managed campaigns are reviewed by NextBanyan; nudge brands on the rest."
              items={q.drafts_to_review}
              empty="No drafts waiting."
              render={(i) => <span className="text-xs text-muted">{i.note}</span>}
            />
            {q.invoices_due.length > 0 && (
              <Card className="lg:col-span-2">
                <CardHeader
                  title={`Invoices to create (${q.invoices_due.length})`}
                  description="These campaigns have ended and some finished work isn't on an invoice yet. Open the campaign to create it."
                />
                <ul className="-my-2 divide-y divide-line">
                  {q.invoices_due.map((c) => (
                    <li key={c.campaign_id}>
                      <Link to={`/admin/launch/${c.campaign_id}`} className="flex flex-wrap items-center justify-between gap-3 py-2.5 hover:bg-cream">
                        <span>
                          <span className="font-semibold">{c.title}</span> <span className="text-sm text-muted">· {c.business_name}</span>
                        </span>
                        <span className="text-sm font-bold">{formatINR(c.amount_paise)}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              </Card>
            )}
            <Card className="lg:col-span-2">
              <CardHeader title="Campaign money" description="Collect from brands before paying pages; refund what's unused when a campaign ends." />
              {q.funding.length === 0 ? (
                <p className="text-sm text-muted">All settled.</p>
              ) : (
                <ul className="-my-2 divide-y divide-line">
                  {q.funding.map((f) => (
                    <li key={f.campaign_id}>
                      <Link to={`/admin/launch/${f.campaign_id}`} className="flex flex-wrap items-center justify-between gap-3 py-2.5 hover:bg-cream">
                        <span>
                          <span className="font-semibold">{f.title}</span> <span className="text-sm text-muted">· {f.business_name}</span>
                        </span>
                        <span className="text-right text-sm">
                          {f.status === "active" ? (
                            <>
                              Received {formatINR(f.funded_paise)} of {formatINR(f.plan_total_paise)} cap
                            </>
                          ) : (
                            <>
                              Owed {formatINR(f.owed_paise)} · received {formatINR(f.funded_paise)}
                            </>
                          )}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
        )}
      </QueryState>
    </>
  );
}
