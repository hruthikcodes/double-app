import { Link } from "react-router";

import { Badge, StatusBadge } from "@/components/ui";
import { formatDate, formatINR } from "@/lib/format";
import { accountTypeLabel, type Booking } from "@/lib/types";

import { BOOKING_TONE, bookingStatus } from "./api";

/** One booking in a list for the NextBanyan team. */
export function BookingRow({ booking: b }: { booking: Booking }) {
  return (
    <li>
      <Link to={`/admin/launch/bookings/${b.id}`} className="flex flex-wrap items-center gap-3 px-5 py-4 hover:bg-cream">
        <div className="min-w-0 flex-1 basis-60">
          <p className="font-bold">
            @{b.page.handle}{" "}
            <span className="font-normal text-muted">
              · {b.campaign.title} · {b.campaign.business_name}
            </span>
          </p>
          <p className="text-sm text-muted">
            {accountTypeLabel(b.account_type)} · {b.wave.name} · {formatINR(b.base_paise)}
            {b.bonus_paise > 0 && ` + ${formatINR(b.bonus_paise)} bonus`}
          </p>
          <p className="text-xs text-muted">{b.next_step ?? `Updated ${formatDate(b.updated_at)}`}</p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <StatusBadge status={BOOKING_TONE[b.status] ?? b.status} label={bookingStatus(b, "brand")} />
          {b.awaiting === "double" && <Badge tone="dark">Your turn</Badge>}
        </div>
      </Link>
    </li>
  );
}
