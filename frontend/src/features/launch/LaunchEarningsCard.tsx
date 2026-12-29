import { Link } from "react-router";

import { Card, CardHeader, Stat, StatusBadge } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { formatDateTime, formatINR, formatNumber } from "@/lib/format";

import { BOOKING_TONE, bookingStatus, useLaunchEarnings } from "./api";

/** A page's or designer's Launch Campaign money: earned, paid by NextBanyan, still owed, and still to earn. */
export function LaunchEarningsCard() {
  const earnings = useLaunchEarnings();
  const isDesigner = useMe().data?.influencer?.account_type === "designer";
  const e = earnings.data;
  if (!e || (!isDesigner && e.rows.length === 0 && e.earned_paise === 0)) return null;
  return (
    <Card>
      <CardHeader
        title="Launch Campaigns"
        description={
          isDesigner
            ? "NextBanyan pays these: your fee within 48 hours of the brand approving each design."
            : "NextBanyan pays these: base fees within 48 hours of verifying your post, bonuses once results are confirmed."
        }
      />
      <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Earned" value={formatINR(e.earned_paise)} hint={`${formatNumber(e.delivered_posts)} ${isDesigner ? "approved design" : "verified post"}${e.delivered_posts === 1 ? "" : "s"}`} />
        <Stat label="Paid to you" value={formatINR(e.paid_paise)} />
        <Stat label="Owed to you" value={formatINR(e.owed_paise)} />
        <Stat label="Still to earn" value={formatINR(e.upcoming_paise)} hint={isDesigner ? "If your designs are approved" : "If you deliver and hit bonuses"} />
      </dl>
      {e.rows.length === 0 && <p className="mt-4 text-sm text-muted">Nothing yet. Designs you accept show up here.</p>}
      <ul className="mt-4 divide-y divide-line">
        {e.rows.map((r) => (
          <li key={r.booking_id}>
            <Link to={`/app/offers/${r.booking_id}`} className="flex flex-wrap items-center justify-between gap-3 py-3 hover:bg-cream">
              <div className="min-w-0">
                <p className="font-bold">{r.campaign_title}</p>
                <p className="text-sm text-muted">
                  {r.business_name} · {r.wave_name}
                </p>
              </div>
              <div className="text-right text-sm">
                <StatusBadge status={BOOKING_TONE[r.status] ?? r.status} label={bookingStatus(r, "page")} />
                <p className="mt-1">
                  Earned {formatINR(r.earned_paise)} · paid {formatINR(r.paid_paise)}
                </p>
                {r.due_at && <p className="text-xs text-muted">due by {formatDateTime(r.due_at)}</p>}
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  );
}
