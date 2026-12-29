import { ButtonLink } from "@/components/ui";
import { MarketingLayout } from "@/components/layout/MarketingLayout";
import { CheckList, CtaBand, Section, StepsTimeline } from "@/features/marketing/blocks";
import { useDocumentTitle } from "@/lib/useDocumentTitle";

const WEIGHTS = [
  { points: 40, label: "Followers in your target areas" },
  { points: 25, label: "Followers in your target age range" },
  { points: 15, label: "Followers in your city" },
  { points: 10, label: "A matching niche, such as food" },
  { points: 10, label: "Past results: verified bills and conversion" },
];

const ROLES = [
  {
    title: "Businesses",
    items: [
      "Add your business and branches, with the area each branch is in.",
      "Create a campaign: the offer, terms, commission, budget, dates and the branches where codes work.",
      "Invite influencers from the ranked list, then accept or counter their replies.",
      "Watch codes, verified bills, sales and cost per bill per influencer. Export a CSV any time.",
    ],
  },
  {
    title: "Influencers",
    items: [
      "Create your profile and share where your followers live: cities, areas and age groups.",
      "Upload an insights screenshot. The NextBanyan team verifies your profile before businesses see it.",
      "Accept, decline or counter proposals. Accepted deals get an offer link for your bio.",
      "See every verified bill and the commission owed to you, and confirm payments as they arrive.",
    ],
  },
  {
    title: "Customers",
    items: [
      "Tap the link in the influencer's bio and press Get my code.",
      "Show the code (or its QR) at checkout before it expires.",
      "No account and no app needed.",
    ],
  },
  {
    title: "Café staff",
    items: [
      "Open NextBanyan on any phone, type or scan the code, and see the offer it's for.",
      "Enter the bill number and amount, and confirm. It takes seconds.",
      "Mark a bill refunded within the refund window if the order is returned.",
    ],
  },
];

export default function HowItWorksPage() {
  useDocumentTitle("How it works");
  return (
    <MarketingLayout>
      <section className="mx-auto max-w-6xl px-5 pb-4 pt-12 sm:pt-16">
        <p className="text-sm font-bold uppercase tracking-widest text-forest">How it works</p>
        <h1 className="mt-2 max-w-3xl text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl">From a Reel to a receipt</h1>
        <p className="mt-4 max-w-2xl text-lg text-muted">
          NextBanyan connects local businesses with influencers whose followers live nearby, gives every viewer a one-time
          code, and tracks every verified sale.
        </p>
      </section>

      <Section id="flow" title="Four steps">
        <StepsTimeline />
      </Section>

      <div className="bg-paper">
        <Section id="roles" title="What each person does">
          <div className="grid gap-6 md:grid-cols-2">
            {ROLES.map((r) => (
              <article key={r.title} className="rounded-[var(--radius-card)] bg-cream p-6 sm:p-8">
                <h3 className="text-xl font-extrabold">{r.title}</h3>
                <div className="mt-4">
                  <CheckList items={r.items} />
                </div>
              </article>
            ))}
          </div>
        </Section>
      </div>

      <Section
        id="matching"
        eyebrow="Matching, explained"
        title="A transparent score out of 100"
        intro="Influencers are ranked by the audience data they share and NextBanyan verifies. Every result shows why it ranks where it does, for example: “18% of followers in Chandanagar · 64% in Hyderabad · 71% aged 18–34 · food”."
      >
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {WEIGHTS.map((w) => (
            <li key={w.label} className="rounded-[var(--radius-card)] bg-paper p-5 ring-1 ring-line">
              <p className="text-3xl font-extrabold">{w.points}</p>
              <p className="mt-1 text-sm text-muted">{w.label}</p>
            </li>
          ))}
        </ul>
      </Section>

      <div className="bg-paper">
        <Section
          id="trust"
          eyebrow="Honest numbers"
          title="Only verified bills count"
          intro="Bills become verified after the refund window (3 days by default). Until then they're pending, and refunded or rejected bills never count toward commission or fees."
        >
          <CheckList
            items={[
              "A code works once, at the campaign's branches, before it expires.",
              "The same bill number can't be used twice at a branch.",
              "Unusual patterns go to the NextBanyan team for review: the same phone twice in a campaign, a code used within a minute of being issued, one cashier redeeming many codes in minutes, or a bill far above the campaign's usual size.",
              "Offers stop issuing codes when the budget or redemption limit is reached, or the campaign ends.",
            ]}
          />
        </Section>
      </div>

      <div className="pt-16">
        <CtaBand title="Ready to try it?" text="Set up in minutes. You only pay NextBanyan for verified bills.">
          <ButtonLink to="/signup?as=business">I'm a business</ButtonLink>
          <ButtonLink to="/signup?as=influencer" variant="secondary">
            I'm an influencer
          </ButtonLink>
        </CtaBand>
      </div>
    </MarketingLayout>
  );
}
