import { ButtonLink } from "@/components/ui";
import { MarketingLayout } from "@/components/layout/MarketingLayout";
import { campaignFee, usePricing } from "@/features/marketing/api";
import { CheckList, CtaBand, OfferPhone, ReceiptCard, RoleCtas, Section, StepsTimeline } from "@/features/marketing/blocks";
import { formatINR } from "@/lib/format";
import { useDocumentTitle } from "@/lib/useDocumentTitle";

export default function HomePage() {
  useDocumentTitle(null);
  const pricing = usePricing();
  const fee = formatINR(pricing.fee_per_bill_paise);
  const cap = formatINR(pricing.fee_cap_paise);

  return (
    <MarketingLayout>
      {/* Hero */}
      <section className="mx-auto grid max-w-6xl items-center gap-12 px-5 pb-20 pt-10 sm:pt-16 lg:grid-cols-[1.15fr_1fr]">
        <div>
          <p className="inline-block rounded-full bg-mint px-3 py-1 text-sm font-semibold text-forest">From a Reel to a receipt</p>
          <h1 className="mt-5 text-4xl font-extrabold leading-[1.1] tracking-tight sm:text-5xl lg:text-6xl">
            NextBanyan helps local businesses find influencers who reach the right customers.
          </h1>
          <p className="mt-5 max-w-xl text-lg text-muted sm:text-xl">Both sides can track sales linked to each promotion.</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <RoleCtas />
          </div>
          <p className="mt-6 text-sm text-muted">
            Pilot pricing: {fee} per verified bill, capped at {cap} per campaign.
          </p>
        </div>
        <div className="pb-6">
          <OfferPhone />
        </div>
      </section>

      {/* From a Reel to a receipt */}
      <div className="bg-paper">
        <Section
          id="steps"
          eyebrow="How it works"
          title="From a Reel to a receipt"
          intro="A café in Chandanagar wants more young customers. NextBanyan suggests food influencers with many followers nearby, and every sale from the promotion is tracked."
        >
          <StepsTimeline />
          <ButtonLink to="/how-it-works" variant="secondary" className="mt-10">
            See the details
          </ButtonLink>
        </Section>
      </div>

      {/* Three ways to promote */}
      <Section
        id="products"
        eyebrow="One platform"
        title="Promote anything, from a neighbourhood café to a movie release"
        intro="The same creator database, audience data, payments and reporting, three ways."
      >
        <div className="grid gap-5 md:grid-cols-3">
          {[
            {
              title: "Local Promotions",
              who: "Restaurants, cafés, gyms and salons",
              text: "Influencers with followers nearby share a one-time code. You pay commission only on verified bills.",
              to: "/how-it-works",
              cta: "How it works",
            },
            {
              title: "Creator Promotions",
              who: "Brands booking specific creators",
              text: "Hand-pick creators and send fixed offers: base fee plus a bonus for results, terms shown up front.",
              to: "/launch",
              cta: "See Launch Campaigns",
            },
            {
              title: "Launch Campaigns",
              who: "Movies, car launches, cosmetics, apps, PR agencies",
              text: "Dozens of meme, movie, college and city pages promote your release at once. One brief, one payment.",
              to: "/launch",
              cta: "Plan a launch",
            },
          ].map((p) => (
            <article key={p.title} className="flex flex-col rounded-[var(--radius-card)] bg-paper p-6 ring-1 ring-line">
              <h3 className="text-xl font-extrabold">{p.title}</h3>
              <p className="mt-1 text-sm font-semibold text-forest">{p.who}</p>
              <p className="mt-3 flex-1 text-muted">{p.text}</p>
              <ButtonLink to={p.to} variant="secondary" size="sm" className="mt-5 self-start">
                {p.cta}
              </ButtonLink>
            </article>
          ))}
        </div>
      </Section>

      {/* Who earns what */}
      <Section
        id="earnings"
        eyebrow="Who earns what?"
        title="Exact numbers on every bill"
        intro="Commission and fees come from the paid bill, after NextBanyan checks it for duplicates and refunds."
      >
        <div className="grid items-center gap-10 lg:grid-cols-2">
          <ReceiptCard pricing={pricing} />
          <CheckList
            items={[
              <>
                <strong>The café pays the influencer directly.</strong> NextBanyan doesn't handle that money; it tracks what is owed and what has been paid, and both sides confirm.
              </>,
              <>
                <strong>NextBanyan invoices the café separately</strong> for its fee: {fee} per verified bill, never on refunded or rejected bills.
              </>,
              <>
                <strong>Both sides see the same verified numbers</strong>: codes issued, bills, sales and commission.
              </>,
            ]}
          />
        </div>
      </Section>

      {/* For each side */}
      <div className="bg-paper">
        <Section id="sides" eyebrow="Who it's for" title="Good for the shop and the creator">
          <div className="grid gap-6 lg:grid-cols-2">
            <article className="flex flex-col rounded-[var(--radius-card)] bg-cream p-6 sm:p-8">
              <h3 className="text-2xl font-extrabold">For business owners</h3>
              <div className="mt-5 flex-1">
                <CheckList
                  items={[
                    "Find influencers whose followers live near your shop, ranked by area and age.",
                    "Owe commission only on verified bills: duplicates and refunds are filtered out.",
                    "Compare sales and cost per bill to see who's worth booking again.",
                    "Your staff redeem codes on any phone in seconds.",
                  ]}
                />
              </div>
              <ButtonLink to="/signup?as=business" className="mt-6 self-start">
                I'm a business
              </ButtonLink>
            </article>
            <article className="flex flex-col rounded-[var(--radius-card)] bg-ink p-6 text-cream sm:p-8">
              <h3 className="text-2xl font-extrabold">For influencers</h3>
              <div className="mt-5 flex-1">
                <CheckList
                  items={[
                    "Earn commission even with a small local following.",
                    "One link in your bio. Every code is tracked to you.",
                    "Use your verified sales record to win repeat deals.",
                    "Get paid directly by the business and confirm each payment.",
                  ]}
                />
              </div>
              <ButtonLink to="/signup?as=influencer" variant="accent" className="mt-6 self-start">
                I'm an influencer
              </ButtonLink>
            </article>
          </div>
        </Section>
      </div>

      {/* Pricing */}
      <Section
        id="pricing"
        eyebrow="How NextBanyan makes money"
        title={`${fee} per verified bill. Never more than ${cap} a campaign.`}
        intro={`Example: 40 verified bills = ${formatINR(campaignFee(40, pricing))} to NextBanyan. Once a campaign reaches the cap, later bills carry no NextBanyan fee.`}
      >
        <div className="grid gap-6 md:grid-cols-2">
          <div className="rounded-[var(--radius-card)] bg-paper p-6 shadow-card ring-1 ring-line">
            <p className="text-sm font-bold uppercase tracking-widest text-forest">Pilot pricing · now</p>
            <p className="mt-3 text-3xl font-extrabold">{fee} per verified bill</p>
            <p className="mt-2 text-muted">Capped at {cap} per campaign. No sign-up fee, nothing on refunded bills.</p>
          </div>
          <div className="rounded-[var(--radius-card)] bg-paper p-6 ring-1 ring-line">
            <p className="text-sm font-bold uppercase tracking-widest text-muted">Later</p>
            <p className="mt-3 text-3xl font-extrabold">Monthly per branch</p>
            <p className="mt-2 text-muted">A subscription per branch will replace the per-bill fee for that branch's campaigns.</p>
          </div>
        </div>
        <ButtonLink to="/pricing" variant="secondary" className="mt-8">
          Pricing details
        </ButtonLink>
      </Section>

      <CtaBand
        title="Want us to run it for you?"
        text="Tell us about your business. The NextBanyan team will choose and invite the right local influencers for you."
      >
        <ButtonLink to="/contact">Talk to the NextBanyan team</ButtonLink>
        <ButtonLink to="/signup?as=business" variant="secondary">
          Set it up myself
        </ButtonLink>
      </CtaBand>
    </MarketingLayout>
  );
}
