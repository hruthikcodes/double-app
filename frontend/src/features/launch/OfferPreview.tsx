import clsx from "clsx";
import type { ReactNode } from "react";

import { formatDateTime, formatINR } from "@/lib/format";

export type OfferTerms = {
  title: string;
  businessName?: string;
  waveName?: string;
  publishFrom?: string | null;
  publishUntil?: string | null;
  basePaise: number;
  bonusPaise: number;
  brief: string;
  deliverables: string;
  bonusCondition: string | null;
  paymentTerms: string;
  guidelines?: string[];
  dosAndDonts?: string | null;
  /** Set for a meme designer's offer: paid per approved design, due before posting starts. */
  designDueAt?: string | null;
};

/** What a page owner or designer sees before accepting: the money first, then exactly what to make. */
export function OfferPreview({ offer, footer, className }: { offer: OfferTerms; footer?: ReactNode; className?: string }) {
  const hasBonus = offer.bonusPaise > 0 && !!offer.bonusCondition;
  const isDesign = !!offer.designDueAt;
  return (
    <div className={clsx("flex flex-col gap-4", className)}>
      <div>
        {offer.businessName && <p className="text-sm font-semibold text-forest">{offer.businessName}</p>}
        <h3 className="text-xl font-extrabold tracking-tight">{offer.title}</h3>
        {offer.waveName && <p className="text-sm text-muted">{offer.waveName}</p>}
      </div>
      <dl className="rounded-2xl bg-mint/60 p-4 text-sm">
        <div className="flex items-baseline justify-between gap-3">
          <dt className="text-muted">{isDesign ? "Your fee, once the brand approves" : "Base on verified delivery"}</dt>
          <dd className="text-2xl font-extrabold tabular-nums text-forest">{formatINR(offer.basePaise)}</dd>
        </div>
        {hasBonus && (
          <div className="mt-1 flex justify-between gap-3">
            <dt className="text-muted">Performance bonus</dt>
            <dd className="font-bold tabular-nums">{formatINR(offer.bonusPaise)}</dd>
          </div>
        )}
        {!isDesign && (
          <div className="mt-3 flex justify-between gap-3 border-t border-forest/15 pt-3">
            <dt className="font-bold">Maximum earnings</dt>
            <dd className="font-extrabold tabular-nums">{formatINR(offer.basePaise + (hasBonus ? offer.bonusPaise : 0))}</dd>
          </div>
        )}
      </dl>
      <dl className="flex flex-col gap-3 text-sm">
        <div>
          <dt className="font-bold">What to make</dt>
          <dd className="whitespace-pre-line text-ink">{offer.brief}</dd>
        </div>
        <div>
          <dt className="font-bold">Deliverables</dt>
          <dd className="whitespace-pre-line">{offer.deliverables}</dd>
        </div>
        {offer.designDueAt && (
          <div>
            <dt className="font-bold">Send it by</dt>
            <dd>{formatDateTime(offer.designDueAt)}, when the pages start posting</dd>
          </div>
        )}
        {!isDesign && offer.publishFrom && offer.publishUntil && (
          <div>
            <dt className="font-bold">When to post</dt>
            <dd>
              {formatDateTime(offer.publishFrom)} – {formatDateTime(offer.publishUntil)}
            </dd>
          </div>
        )}
        {hasBonus && (
          <div>
            <dt className="font-bold">Bonus condition</dt>
            <dd>{offer.bonusCondition}.</dd>
          </div>
        )}
        <div>
          <dt className="font-bold">Payment</dt>
          <dd>{offer.paymentTerms}</dd>
        </div>
        {offer.dosAndDonts && (
          <div>
            <dt className="font-bold">Do's and don'ts</dt>
            <dd className="whitespace-pre-line">{offer.dosAndDonts}</dd>
          </div>
        )}
        {offer.guidelines && offer.guidelines.length > 0 && (
          <div>
            <dt className="font-bold">{isDesign ? "Rules for your design" : "Rules for every post"}</dt>
            <dd>
              <ul className="list-disc space-y-0.5 pl-5">
                {offer.guidelines.map((g) => (
                  <li key={g}>{g}</li>
                ))}
              </ul>
            </dd>
          </div>
        )}
      </dl>
      {footer}
    </div>
  );
}
