import { Link } from "react-router";

import { Badge, StatusBadge } from "@/components/ui";
import { formatBps, formatDate, formatINR } from "@/lib/format";
import type { CampaignListItem } from "@/lib/types";

/** One local campaign in a list. `base` is where campaign pages live for whoever looks. */
export function CampaignRow({ campaign: c, base, showBusiness }: { campaign: CampaignListItem; base: string; showBusiness?: boolean }) {
  return (
    <li>
      <Link to={`${base}/${c.id}`} className="flex flex-wrap items-center gap-3 px-5 py-4 hover:bg-cream">
        <div className="min-w-0 flex-1">
          <p className="font-bold">
            {c.title} {c.is_managed && <Badge tone="dark">Managed</Badge>}
          </p>
          <p className="truncate text-sm text-muted">
            {showBusiness && `${c.business_name} · `}
            {c.offer_text}
          </p>
          <p className="text-xs text-muted">
            {formatDate(c.starts_at)} – {formatDate(c.ends_at)} · {formatBps(c.default_commission_bps)} · budget {formatINR(c.budget_paise)}
          </p>
        </div>
        <div className="flex flex-col items-end gap-1 text-right text-xs text-muted">
          <StatusBadge status={c.status} />
          <span>
            {c.accepted_deals} live · {c.open_proposals} pending
          </span>
        </div>
      </Link>
    </li>
  );
}
