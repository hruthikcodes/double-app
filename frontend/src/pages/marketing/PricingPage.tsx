import { ButtonLink } from "@/components/ui";
import { MarketingLayout } from "@/components/layout/MarketingLayout";
import { campaignFee, usePricing } from "@/features/marketing/api";
import { CheckList, CtaBand, ReceiptCard, RoleCtas, Section } from "@/features/marketing/blocks";
import { formatINR, formatNumber } from "@/lib/format";
import { useDocumentTitle } from "@/lib/useDocumentTitle";

const FAQ = [
  {
    q: "Who pays the influencer?",
    a: "You do, directly: UPI, bank transfer or cash, at the commission you agreed in the deal. NextBanyan shows what's owed for verified bills, you record each payment, and the influencer confirms it.",
  },
  {
    q: "What is a verified bill?",
    a: "A paid bill linked to a one-time code that wasn't refunded during the refund window (3 days by default), isn't a duplicate, and wasn't rejected after a fraud review.",
  },
  {
    q: "When does NextBanyan invoice me?",
    a: "Monthly, for the verified bills of the previous month (or per campaign if you prefer). There is no card payment in the app yet; pay by bank transfer or UPI and quote the invoice number.",
  },
  {
    q: "Are taxes included?",
    a: "Prices are shown before any applicable taxes. Tax on invoices is set up with our accountant.",
  },
  {
    q: "Can NextBanyan run the campaign for me?",
    a: "Yes. Tell us about your business and the NextBanyan team will choose and invite influencers for you. Pricing is the same.",
  },
];

export default function PricingPage() {
  useDocumentTitle("Pricing");
  const pricing = usePricing();
  const fee = formatINR(pricing.fee_per_bill_paise);
  const cap = formatINR(pricing.fee_cap_paise);
  const capBills = Math.ceil(pricing.fee_cap_paise / Math.max(pricing.fee_per_bill_paise, 1));
  const examples = [10, 40, capBills, capBills + 30];

  return (
    <MarketingLayout>
      <section className="mx-auto max-w-6xl px-5 pb-8 pt-12 sm:pt-16">
        <p className="text-sm font-bold uppercase tracking-widest text-forest">Pricing</p>
        <h1 className="mt-2 max-w-3xl text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl">
          Pay NextBanyan only for verified bills.
        </h1>
        <p className="mt-4 max-w-2xl text-lg text-muted">
          Pilot pricing is {fee} per verified bill, capped at {cap} per campaign. Influencer commission is separate and
          paid by you directly.
        </p>
      </section>

      <Section id="pilot" title="Pilot pricing" className="!pt-6">
        <div className="grid items-start gap-8 lg:grid-cols-[1fr_1fr]">
          <div className="rounded-[var(--radius-card)] bg-ink p-6 text-cream shadow-card sm:p-8">
            <p className="text-sm font-bold uppercase tracking-widest text-lime">Per verified bill</p>
            <p className="mt-3 text-5xl font-extrabold tracking-tight">{fee}</p>
            <p className="mt-2 text-cream/80">Capped at {cap} per campaign. Bills after the cap carry no NextBanyan fee.</p>
            <div className="mt-6">
              <CheckList
                items={[
                  "No sign-up or monthly fee during the pilot",
                  "Nothing on refunded, rejected or duplicate bills",
                  "The bill that crosses the cap pays only the remainder",
                ]}
              />
            </div>
          </div>
          <div>
            <h3 className="text-lg font-bold">What a campaign costs in NextBanyan fees</h3>
            <table className="mt-3 w-full text-left">
              <caption className="sr-only">NextBanyan fee by number of verified bills in one campaign</caption>
              <thead>
                <tr className="border-b-2 border-ink">
                  <th scope="col" className="py-2 font-bold">Verified bills</th>
                  <th scope="col" className="py-2 text-right font-bold">NextBanyan fee</th>
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {examples.map((n) => (
                  <tr key={n} className="border-b border-line">
                    <th scope="row" className="py-3 font-semibold">{formatNumber(n)}</th>
                    <td className="py-3 text-right">
                      {formatINR(campaignFee(n, pricing))}
                      {n * pricing.fee_per_bill_paise >= pricing.fee_cap_paise && (
                        <span className="ml-2 rounded-full bg-mint px-2 py-0.5 text-xs font-bold text-forest">cap</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-3 text-sm text-muted">
              Fee and cap are fixed when a campaign is created, so later price changes never affect a running campaign.
            </p>
          </div>
        </div>
      </Section>

      <div className="bg-paper">
        <Section id="split" title="Who earns what on a ₹600 bill" intro="With a 10% commission agreed in the deal:">
          <ReceiptCard pricing={pricing} />
        </Section>
      </div>

      <Section id="later" eyebrow="Later" title="Monthly subscription per branch" intro="For busy branches, a monthly subscription will replace the per-bill fee for that branch's campaigns. Pilot customers can switch when it launches." />

      <div className="bg-paper">
        <Section id="faq" title="Questions">
          <dl className="grid gap-4 md:grid-cols-2">
            {FAQ.map((f) => (
              <div key={f.q} className="rounded-[var(--radius-card)] bg-cream p-6">
                <dt className="text-lg font-bold">{f.q}</dt>
                <dd className="mt-2 text-muted">{f.a}</dd>
              </div>
            ))}
          </dl>
        </Section>
      </div>

      <div className="pt-16">
        <CtaBand title="Start with one campaign" text="Set up your business in a few minutes, or let the NextBanyan team run it for you.">
          <RoleCtas />
          <ButtonLink to="/contact" variant="secondary">
            Run it for me
          </ButtonLink>
        </CtaBand>
      </div>
    </MarketingLayout>
  );
}
