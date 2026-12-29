import clsx from "clsx";
import { useState } from "react";

import { MarketingLayout } from "@/components/layout/MarketingLayout";
import { Button, ButtonLink, SelectField } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import { useLaunchTemplates } from "@/features/launch/api";
import { OfferPreview } from "@/features/launch/OfferPreview";
import { PlanSummary } from "@/features/launch/PlanSummary";
import { CheckList, CtaBand, Section } from "@/features/marketing/blocks";
import { formatBps, formatINR } from "@/lib/format";
import { bonusForBase, planTotals } from "@/lib/launchFees";
import { PAGE_TYPES } from "@/lib/types";
import { useDocumentTitle } from "@/lib/useDocumentTitle";

const PRESETS = [
  {
    key: "movie",
    label: "Movie",
    title: "Telugu film · Opening weekend",
    where: "Hyderabad · Cinema and college pages",
    brief: "The group chat that takes three days to pick a showtime. Use the approved release date and booking link.",
    pageType: "Meme pages",
    condition: "100 valid ticket-link clicks in 24 hours",
  },
  {
    key: "car",
    label: "Car launch",
    title: "New compact SUV · Launch week",
    where: "Telangana and Andhra Pradesh · Auto and city pages",
    brief: "The family debate about which car to buy, settled by a test drive. Show the approved launch price and booking link.",
    pageType: "Auto pages",
    condition: "3 confirmed test drives in 7 days",
  },
  {
    key: "cosmetics",
    label: "Cosmetics",
    title: "Monsoon skincare range",
    where: "Hyderabad · Fashion and beauty pages",
    brief: "The 'it's humid again' morning routine, fixed in one step.",
    pageType: "Fashion and beauty pages",
    condition: "10 verified purchases in 3 days",
  },
] as const;

const PAGE_COUNTS = [5, 10, 20, 40, 80];
const BASES = [250_000, 300_000, 350_000, 400_000, 500_000];
const PAYMENT_TERMS = "Base fee within 48 hours of verification. Bonus after results are confirmed.";
const DELIVERABLES = "One original meme and a 24-hour Story with your tracking link. Get draft approval and label both as ads.";

const FLOW = [
  { title: "Brand creates a campaign", text: "Industry, budget, audience, language and posting waves." },
  { title: "NextBanyan matches the pages", text: "Ranked by local audience, age, reach, shares, track record and price." },
  { title: "Pages receive fixed offers", text: "Terms up front. If a page says no or doesn't answer in 24 hours, the next best page gets it." },
  { title: "Pages submit original content", text: "Drafts must be labelled as ads; the brand approves or asks for changes." },
  { title: "Posts go live on schedule", text: "Each page posts in its wave's window with its own tracking link." },
  { title: "NextBanyan verifies results", text: "Live post, ad label, valid clicks and confirmed results. Odd patterns get a human check." },
  { title: "Payments and bonuses", text: "Pages are paid within 48 hours of verification; bonuses once results are confirmed." },
];

const INDUSTRIES = [
  ["Movies", "Relatable memes around opening weekend", "Ticket-link clicks"],
  ["Cars", "Humorous family car-buying situations", "Confirmed test drives"],
  ["Cosmetics", "Relatable beauty and lifestyle memes", "Verified purchases"],
  ["Restaurants", "Food and friendship memes", "Redeemed coupons"],
  ["Fashion", "College and outfit-related humour", "Completed orders"],
  ["Events", "Weekend plan memes", "Ticket purchases"],
  ["Mobile apps", "Everyday problems solved by the app", "Verified installs"],
] as const;

const DESIGNER_STEPS = [
  { title: "Show your work", text: "Sign up as a creator, choose “Meme designer” and add 3 to 8 memes you made. The NextBanyan team checks them." },
  { title: "Say yes to an offer", text: "Each offer has a fixed fee, a brief and a deadline. No pitching and no haggling." },
  { title: "Get paid when it's approved", text: "NextBanyan pays your fee within 48 hours of the brand approving your design." },
] as const;

function Calculator({ feeBps }: { feeBps: number }) {
  const [preset, setPreset] = useState<(typeof PRESETS)[number]["key"]>("movie");
  const [pages, setPages] = useState(10);
  const [base, setBase] = useState(350_000);
  const [preview, setPreview] = useState(false);
  const p = PRESETS.find((x) => x.key === preset)!;
  const bonus = bonusForBase(base);
  const plan = planTotals([{ pages, base_paise: base, bonus_paise: bonus }], feeBps);

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div className="rounded-[var(--radius-card)] bg-paper p-5 shadow-card ring-1 ring-line sm:p-6">
        <p className="text-sm font-semibold text-muted">Plan a campaign</p>
        <div role="tablist" aria-label="Example campaign" className="mt-3 grid grid-cols-3 gap-2">
          {PRESETS.map((x) => (
            <button
              key={x.key}
              role="tab"
              aria-selected={preset === x.key}
              className={clsx(
                "rounded-xl border px-3 py-2 text-sm font-bold",
                preset === x.key ? "border-ink bg-lime-soft" : "border-line bg-paper hover:bg-mint/60",
              )}
              onClick={() => setPreset(x.key)}
            >
              {x.label}
            </button>
          ))}
        </div>
        <p className="mt-4 font-bold">{p.title}</p>
        <p className="text-sm text-muted">{p.where}</p>
        <p className="text-sm text-muted">
          Bonus per page for {p.condition}
        </p>
        <div className="mt-4 grid grid-cols-2 gap-3">
          <SelectField label={p.pageType} value={pages} onChange={(e) => setPages(Number(e.target.value))}>
            {PAGE_COUNTS.map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </SelectField>
          <SelectField label="Base per page" value={base} onChange={(e) => setBase(Number(e.target.value))}>
            {BASES.map((b) => (
              <option key={b} value={b}>
                {formatINR(b)}
              </option>
            ))}
          </SelectField>
        </div>
        <PlanSummary plan={plan} feeBps={feeBps} className="mt-4" />
        <Button block className="mt-4" onClick={() => setPreview(true)}>
          Preview a page owner's offer →
        </Button>
      </div>
      <div className={clsx("rounded-[var(--radius-card)] bg-paper p-5 shadow-card ring-1 ring-line sm:p-6", !preview && "hidden lg:block lg:opacity-60")}>
        <p className="mb-3 text-sm font-semibold text-muted">What a page owner sees</p>
        <OfferPreview
          offer={{
            title: p.title,
            basePaise: base,
            bonusPaise: bonus,
            brief: p.brief,
            deliverables: DELIVERABLES,
            bonusCondition: p.condition,
            paymentTerms: PAYMENT_TERMS,
          }}
          footer={
            preview ? (
              <Button variant="secondary" onClick={() => setPreview(false)}>
                ← Edit campaign
              </Button>
            ) : undefined
          }
        />
      </div>
    </div>
  );
}

export default function LaunchPage() {
  useDocumentTitle("Launch Campaigns");
  const me = useMe();
  const templates = useLaunchTemplates();
  const feeBps = templates.data?.fee_bps ?? 2000;
  const plannerLink = me.data?.user.role === "business_owner" ? "/app/launch/new" : "/signup?as=business";
  const pageLink = me.data?.user.role === "influencer" ? "/app/offers" : "/signup?as=influencer";

  return (
    <MarketingLayout>
      <section className="mx-auto max-w-6xl px-5 pb-12 pt-10 sm:pt-16">
        <p className="inline-block rounded-full bg-mint px-3 py-1 text-sm font-semibold text-forest">Launch Campaigns</p>
        <h1 className="mt-5 max-w-4xl text-4xl font-extrabold leading-[1.1] tracking-tight sm:text-5xl lg:text-6xl">
          Promote a release through dozens of the right pages, in one campaign.
        </h1>
        <p className="mt-5 max-w-2xl text-lg text-muted sm:text-xl">
          Movies, car launches, cosmetics, apps and events. NextBanyan picks meme, movie, college and city pages whose followers match
          your audience, sends fixed offers, checks every post and pays the pages. No negotiating with 80 Instagram admins.
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          <ButtonLink to={plannerLink} size="lg">
            Plan a launch campaign
          </ButtonLink>
          <ButtonLink to={pageLink} size="lg" variant="accent">
            I run a page
          </ButtonLink>
        </div>
      </section>

      <div className="bg-paper">
        <Section id="calculator" eyebrow="Try it" title="Change the pages and the price. See the cap and the offer." intro="Illustrative prices. In the app, NextBanyan suggests prices from what matching pages actually charge.">
          <Calculator feeBps={feeBps} />
        </Section>
      </div>

      <Section id="flow" eyebrow="One-click mass promotion" title="From one brief to 80 posts, without 80 negotiations">
        <ol className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {FLOW.map((s, i) => (
            <li key={s.title} className="rounded-[var(--radius-card)] bg-paper p-5 ring-1 ring-line">
              <span className="grid size-9 place-items-center rounded-full bg-lime font-extrabold">{i + 1}</span>
              <h3 className="mt-3 font-extrabold">{s.title}</h3>
              <p className="mt-1 text-sm text-muted">{s.text}</p>
            </li>
          ))}
        </ol>
        <p className="mt-6 max-w-3xl text-muted">
          Movie releases can run in waves: announcement memes 15 days out, trailer content at 7, advance-booking pushes at 3, opening
          day, and weekend reminders after.
        </p>
      </Section>

      <div className="bg-ink text-cream">
        <Section
          id="pages"
          eyebrow="For page owners"
          title="A steady income from your page, even if you never show your face"
          intro={
            <span className="text-cream/80">
              Every offer is a guaranteed fee for a verified post, plus a bonus when you hit the target. Payment terms are shown before
              you accept.
            </span>
          }
        >
          <div className="grid gap-8 lg:grid-cols-2">
            <div className="rounded-[var(--radius-card)] bg-cream/10 p-6">
              <p className="text-sm font-bold uppercase tracking-widest text-lime">Example</p>
              <p className="mt-3 text-3xl font-extrabold">₹3,500 + ₹500 bonus</p>
              <p className="mt-2 text-cream/80">
                Up to ₹4,000 per campaign. A page that delivers 12 similar campaigns a month could earn ₹42,000–₹48,000, if there are
                enough campaigns for its audience. Illustrative, not a promise.
              </p>
            </div>
            <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {PAGE_TYPES.map((a) => (
                <li key={a.value} className="rounded-2xl bg-cream/10 px-4 py-3">
                  <p className="font-bold">{a.label}</p>
                  <p className="text-sm text-cream/75">{a.promotes}</p>
                </li>
              ))}
            </ul>
          </div>
          <ButtonLink to={pageLink} variant="accent" className="mt-8">
            Join as a page
          </ButtonLink>
        </Section>
      </div>

      <Section
        id="designers"
        eyebrow="For meme designers"
        title="Get paid for your memes, even without followers"
        intro="Not everyone who makes good memes runs a page. Brands book designers next to their pages: you make the meme, they approve it, and the pages post it."
      >
        <div className="grid gap-4 md:grid-cols-3">
          {DESIGNER_STEPS.map((s, i) => (
            <div key={s.title} className="rounded-[var(--radius-card)] bg-paper p-5 ring-1 ring-line">
              <span className="grid size-9 place-items-center rounded-full bg-lime font-extrabold">{i + 1}</span>
              <h3 className="mt-3 font-extrabold">{s.title}</h3>
              <p className="mt-1 text-sm text-muted">{s.text}</p>
            </div>
          ))}
        </div>
        <p className="mt-6 max-w-3xl text-muted">
          Example: a brand books one design at ₹500 and one post at ₹2,500. The designer gets ₹500, the page gets ₹2,500, NextBanyan's fee is
          {" "}{formatINR(planTotals([{ pages: 1, base_paise: 50_000, bonus_paise: 0, is_design: true }, { pages: 1, base_paise: 250_000, bonus_paise: 0 }], feeBps).fee_paise)}
          {", and designers and pages see their earnings separately. Illustrative prices."}
        </p>
        <ButtonLink to={pageLink} className="mt-6">
          Join as a designer
        </ButtonLink>
      </Section>

      <Section id="industries" eyebrow="Playbooks" title="Different industries, different strategies">
        <div className="overflow-x-auto rounded-[var(--radius-card)] bg-paper ring-1 ring-line">
          <table className="w-full min-w-[36rem] text-left text-sm">
            <thead className="bg-ink text-cream">
              <tr>
                <th className="px-4 py-3 font-semibold">Industry</th>
                <th className="px-4 py-3 font-semibold">Creative idea</th>
                <th className="px-4 py-3 font-semibold">What earns the bonus</th>
              </tr>
            </thead>
            <tbody>
              {INDUSTRIES.map(([industry, idea, metric]) => (
                <tr key={industry} className="border-t border-line">
                  <td className="px-4 py-3 font-bold">{industry}</td>
                  <td className="px-4 py-3">{idea}</td>
                  <td className="px-4 py-3">{metric}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <div className="bg-paper">
        <Section id="safeguards" eyebrow="Trust" title="Safeguards built in">
          <div className="grid gap-8 lg:grid-cols-2">
            <CheckList
              items={[
                <>
                  <strong>Every page owner is checked.</strong> They put a one-time code in their bio before getting offers.
                </>,
                <>
                  <strong>Every post is labelled as an ad.</strong> Captions without #ad, Sponsored or Paid partnership near the start are
                  refused, as India's ASCI guidelines require.
                </>,
                <>
                  <strong>Nothing goes live without your approval.</strong> Pages send drafts first.
                </>,
                <>
                  <strong>Authorised material only.</strong> No fake reviews, reactions or misleading claims.
                </>,
              ]}
            />
            <CheckList
              items={[
                <>
                  <strong>Clicks are counted carefully.</strong> One per person per day, bots and link previews ignored, odd patterns held
                  for a human check before any bonus.
                </>,
                <>
                  <strong>Pages are paid fast.</strong> Base fees within 48 hours of verification.
                </>,
                <>
                  <strong>Disputes go to the NextBanyan team</strong>, and unused budget comes back to you.
                </>,
                <>
                  <strong>Honest numbers.</strong> Views are added up page by page, and we say so: followers overlap, so it isn't unique
                  reach.
                </>,
              ]}
            />
          </div>
        </Section>
      </div>

      <Section
        id="pricing"
        eyebrow="Pricing"
        title={`NextBanyan's fee is ${formatBps(feeBps)} of what you pay, and only on delivered work.`}
        intro="You set a cap. You're charged for posts that are verified and bonuses that are earned, plus NextBanyan's fee on those. Unfilled slots and unearned bonuses cost nothing."
      />

      <CtaBand
        title="Launching something soon?"
        text="Plan it yourself in a few minutes, or tell us about it and the NextBanyan team will run it for you."
      >
        <ButtonLink to={plannerLink}>Plan a launch campaign</ButtonLink>
        <ButtonLink to="/contact" variant="secondary">
          Talk to the NextBanyan team
        </ButtonLink>
      </CtaBand>
    </MarketingLayout>
  );
}
