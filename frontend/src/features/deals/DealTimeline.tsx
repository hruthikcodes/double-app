import { formatBps, formatDateTime, formatINR } from "@/lib/format";
import type { DealEvent } from "@/lib/types";

const VERB: Record<DealEvent["type"], string> = {
  proposed: "sent a proposal",
  countered: "sent a counter-offer",
  accepted: "accepted",
  declined: "declined",
  withdrawn: "withdrew the proposal",
  ended: "ended the deal",
};

function who(e: DealEvent): string {
  if (e.actor_side === "system") return "NextBanyan";
  if (e.actor_side === "admin") return `${e.actor_name ?? "NextBanyan team"} (NextBanyan)`;
  return e.actor_name ?? (e.actor_side === "influencer" ? "The influencer" : "The business");
}

export function DealTimeline({ events }: { events: DealEvent[] }) {
  return (
    <ol className="relative flex flex-col gap-5 border-l-2 border-line pl-5">
      {events.map((e) => (
        <li key={e.id} className="relative">
          <span
            aria-hidden="true"
            className="absolute -left-[1.72rem] top-1 h-3 w-3 rounded-full border-2 border-paper bg-forest ring-2 ring-mint"
          />
          <p className="text-sm">
            <span className="font-bold">{who(e)}</span> {VERB[e.type]}
            {e.payload.reason === "campaign_closed" && " (the campaign closed)"}
          </p>
          <p className="text-xs text-muted">{formatDateTime(e.created_at)}</p>
          {(e.type === "proposed" || e.type === "countered" || e.type === "accepted") && e.payload.commission_bps != null && (
            <p className="mt-1 text-sm">
              {formatBps(e.payload.commission_bps)} commission
              {e.payload.budget_paise != null && ` · budget ${formatINR(e.payload.budget_paise)}`}
              {e.payload.previous && e.payload.previous.commission_bps !== e.payload.commission_bps && (
                <span className="text-muted"> (was {formatBps(e.payload.previous.commission_bps)})</span>
              )}
            </p>
          )}
          {e.payload.message && <p className="mt-1 rounded-xl bg-cream px-3 py-2 text-sm">“{e.payload.message}”</p>}
        </li>
      ))}
    </ol>
  );
}
