import { Link } from "react-router";

import { Badge, StatusBadge } from "@/components/ui";
import { DEAL_STATUS_TEXT } from "@/features/deals/api";
import { formatBps, formatDate, formatINR, formatNumber } from "@/lib/format";
import type { Deal } from "@/lib/types";

/** One deal in a list. `perspective` decides whose name is the headline; admins see both. */
export function DealRow({ deal, perspective }: { deal: Deal; perspective: "business" | "influencer" | "admin" }) {
  const mine = deal.awaiting === perspective;
  const waitingFor = deal.awaiting === "influencer" ? `@${deal.influencer.handle}` : deal.campaign.business_name;
  return (
    <li>
      <Link to={`/app/deals/${deal.id}`} className="flex flex-wrap items-center gap-3 px-5 py-4 hover:bg-cream">
        <span
          aria-hidden="true"
          className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-mint font-bold uppercase text-forest"
        >
          {(perspective === "influencer" ? deal.campaign.business_name : deal.influencer.display_name).charAt(0)}
        </span>
        <div className="min-w-0 flex-1">
          {perspective === "admin" ? (
            <p className="font-bold">
              @{deal.influencer.handle}{" "}
              <span className="font-normal text-muted">
                · {deal.campaign.business_name} · {deal.campaign.title}
              </span>
            </p>
          ) : perspective === "business" ? (
            <p className="font-bold">
              {deal.influencer.display_name}{" "}
              <span className="font-normal text-muted">
                @{deal.influencer.handle} · {formatNumber(deal.influencer.follower_count)} followers
              </span>
            </p>
          ) : (
            <p className="font-bold">
              {deal.campaign.business_name} <span className="font-normal text-muted">· {deal.campaign.title}</span>
            </p>
          )}
          <p className="truncate text-sm text-muted">
            {deal.campaign.offer_text} · {formatBps(deal.commission_bps)} commission
            {deal.budget_paise != null && ` · budget ${formatINR(deal.budget_paise)}`}
          </p>
          <p className="text-xs text-muted">
            Updated {formatDate(deal.updated_at)}
            {perspective === "admin" && deal.awaiting && ` · waiting for ${waitingFor}`}
          </p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <StatusBadge status={deal.status} label={DEAL_STATUS_TEXT[deal.status]} />
          {mine && <Badge tone="dark">Your reply</Badge>}
        </div>
      </Link>
    </li>
  );
}
