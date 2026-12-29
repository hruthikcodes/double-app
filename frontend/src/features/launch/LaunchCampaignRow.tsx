import { Link } from "react-router";

import { Badge, StatusBadge } from "@/components/ui";
import { formatDate, formatINR, formatNumber } from "@/lib/format";
import type { LaunchCampaignListItem } from "@/lib/types";

import { INDUSTRY_LABEL, LAUNCH_STATUS_TEXT } from "./api";

/** One Launch Campaign in a list. `base` is where its page lives for whoever looks. */
export function LaunchCampaignRow({ campaign: c, base, showBusiness }: { campaign: LaunchCampaignListItem; base: string; showBusiness?: boolean }) {
  return (
    <li>
      <Link to={`${base}/${c.id}`} className="flex flex-wrap items-center gap-3 px-5 py-4 hover:bg-cream">
        <div className="min-w-0 flex-1">
          <p className="font-bold">
            {c.title} {c.is_managed && <Badge tone="dark">Managed</Badge>}
          </p>
          <p className="truncate text-sm text-muted">
            {showBusiness && `${c.business_name} · `}
            {INDUSTRY_LABEL[c.industry]} · {formatDate(c.starts_at)} – {formatDate(c.ends_at)}
          </p>
          <p className="text-xs text-muted">
            Cap {formatINR(c.plan_total_paise)} of {formatINR(c.budget_paise)} budget
          </p>
        </div>
        <div className="flex flex-col items-end gap-1 text-right text-xs text-muted">
          <StatusBadge status={c.status} label={LAUNCH_STATUS_TEXT[c.status]} />
          <span>
            {formatNumber(c.pages_committed)} of {formatNumber(c.pages_needed)} pages booked
          </span>
        </div>
      </Link>
    </li>
  );
}
