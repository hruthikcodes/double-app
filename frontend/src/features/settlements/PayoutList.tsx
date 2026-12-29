import { Badge, Button } from "@/components/ui";
import type { RecordedPayment } from "@/features/money/UndoPaymentDialog";
import { formatDate, formatDateTime, formatINR, formatPeriod } from "@/lib/format";
import type { Payout } from "@/lib/types";

/** Payment history, from the business's or the influencer's side. */
export function PayoutList({
  payouts,
  perspective,
  onConfirm,
  onUndo,
}: {
  payouts: Payout[];
  perspective: "business" | "influencer";
  onConfirm?: (p: Payout) => void;
  /** Only for the NextBanyan team. */
  onUndo?: (p: RecordedPayment) => void;
}) {
  return (
    <ul className="-mx-5 divide-y divide-line">
      {payouts.map((p) => {
        const who = perspective === "business" ? `@${p.influencer_handle}` : p.business_name;
        return (
          <li key={p.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
            <div className="min-w-0">
              <p className="font-bold">
                {formatINR(p.amount_paise)} <span className="font-normal text-muted">{perspective === "business" ? "to" : "from"}</span>{" "}
                {who}
              </p>
              <p className="text-sm text-muted">
                Paid {formatDate(p.paid_at)} · for {formatPeriod(p.period)} · Ref {p.reference}
              </p>
              {p.note && <p className="text-sm text-muted">“{p.note}”</p>}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {p.influencer_confirmed_at ? (
                <Badge tone="green">Confirmed {formatDateTime(p.influencer_confirmed_at)}</Badge>
              ) : onConfirm ? (
                <Button size="sm" onClick={() => onConfirm(p)}>
                  Confirm received
                </Button>
              ) : (
                <Badge tone="warn">Waiting for confirmation</Badge>
              )}
              {onUndo && (
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    onUndo({
                      kind: "creator",
                      id: p.id,
                      what: `${formatINR(p.amount_paise)} from ${p.business_name} to @${p.influencer_handle}`,
                    })
                  }
                >
                  Undo
                </Button>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}
