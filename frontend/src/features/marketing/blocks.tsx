import clsx from "clsx";
import type { ReactNode } from "react";

import { CheckIcon, PinIcon } from "@/components/icons";
import { ButtonLink } from "@/components/ui";
import { formatINR } from "@/lib/format";

import { type Pricing } from "./api";

export function Section({
  id,
  eyebrow,
  title,
  intro,
  children,
  className,
}: {
  id?: string;
  eyebrow?: string;
  title: ReactNode;
  intro?: ReactNode;
  children?: ReactNode;
  className?: string;
}) {
  const headingId = id ? `${id}-title` : undefined;
  return (
    <section id={id} aria-labelledby={headingId} className={clsx("mx-auto max-w-6xl px-5 py-16 sm:py-20", className)}>
      {eyebrow && <p className="text-sm font-bold uppercase tracking-widest text-forest">{eyebrow}</p>}
      <h2 id={headingId} className="mt-2 max-w-3xl text-3xl font-extrabold leading-tight tracking-tight sm:text-4xl">
        {title}
      </h2>
      {intro && <p className="mt-4 max-w-2xl text-lg text-muted">{intro}</p>}
      {children && <div className="mt-10">{children}</div>}
    </section>
  );
}

export const STEPS = [
  {
    title: "Find a local audience",
    text: "Set your city, areas and age range. NextBanyan ranks influencers by the city, area and age data they share about their followers.",
  },
  {
    title: "Agree on a deal",
    text: "Send an offer, a commission, a budget and dates. The influencer accepts, declines or counters.",
  },
  {
    title: "Share the offer",
    text: "Each deal gets its own offer link for the influencer's bio. Viewers tap Get my code and receive a one-time code.",
  },
  {
    title: "Confirm the sale",
    text: "At checkout, staff link the code to the paid bill. NextBanyan checks for duplicates and refunds before it calculates any fees.",
  },
];

export function StepsTimeline() {
  return (
    <ol className="grid gap-6 md:grid-cols-4 md:gap-5">
      {STEPS.map((s, i) => (
        <li key={s.title} className="relative flex gap-4 md:flex-col">
          {i < STEPS.length - 1 && (
            <span aria-hidden className="absolute left-5 top-12 h-[calc(100%-1.5rem)] w-0.5 bg-line md:left-12 md:top-5 md:h-0.5 md:w-[calc(100%-1.75rem)]" />
          )}
          <span className="relative z-10 grid size-10 shrink-0 place-items-center rounded-full bg-ink text-lg font-extrabold text-lime">
            {i + 1}
          </span>
          <div>
            <h3 className="text-lg font-bold">{s.title}</h3>
            <p className="mt-1 text-muted">{s.text}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}

/** "Who earns what?" — the brand receipt: a ₹600 bill at 10% commission. */
export function ReceiptCard({ pricing, billPaise = 60000, commissionBps = 1000 }: { pricing: Pricing; billPaise?: number; commissionBps?: number }) {
  const commission = Math.floor((billPaise * commissionBps + 5000) / 10000);
  const fee = Math.min(pricing.fee_per_bill_paise, pricing.fee_cap_paise);
  const keeps = billPaise - commission - fee;
  const rows = [
    { label: `Influencer commission (${commissionBps / 100}% of bill)`, value: commission, tone: "bg-lime" },
    { label: "NextBanyan's fee (flat per verified bill)", value: fee, tone: "bg-forest" },
    { label: "Café keeps, before other costs", value: keeps, tone: "bg-ink" },
  ];
  return (
    <figure className="relative mx-auto w-full max-w-sm rounded-[var(--radius-card)] bg-paper p-6 shadow-card ring-1 ring-line">
      <figcaption className="flex items-center justify-between">
        <span className="text-sm font-bold uppercase tracking-widest text-muted">Receipt</span>
        <span className="rounded-full bg-mint px-3 py-1 text-xs font-bold text-forest">Verified bill</span>
      </figcaption>
      <dl className="mt-4">
        <div className="flex items-baseline justify-between border-b-2 border-dashed border-line pb-4">
          <dt className="font-semibold">Customer pays the café</dt>
          <dd className="text-3xl font-extrabold tracking-tight">{formatINR(billPaise)}</dd>
        </div>
        {rows.map((r) => (
          <div key={r.label} className="flex items-center justify-between gap-4 border-b border-dashed border-line py-3 last:border-0">
            <dt className="flex items-center gap-3 text-sm">
              <span aria-hidden className={clsx("size-3 shrink-0 rounded-full", r.tone)} />
              {r.label}
            </dt>
            <dd className="text-lg font-extrabold">{formatINR(r.value)}</dd>
          </div>
        ))}
      </dl>
    </figure>
  );
}

export function CheckList({ items }: { items: ReactNode[] }) {
  return (
    <ul className="flex flex-col gap-3">
      {items.map((item, i) => (
        <li key={i} className="flex gap-3">
          <span aria-hidden className="mt-0.5 grid size-6 shrink-0 place-items-center rounded-full bg-lime text-ink">
            <CheckIcon size={16} />
          </span>
          <span>{item}</span>
        </li>
      ))}
    </ul>
  );
}

/** Decorative phone showing an offer page and its one-time code. */
export function OfferPhone() {
  return (
    <div aria-hidden className="relative mx-auto w-full max-w-[20rem]">
      <div className="rounded-[2.25rem] bg-ink p-3 shadow-2xl">
        <div className="rounded-[1.75rem] bg-cream px-4 pb-5 pt-6">
          <div className="rounded-2xl bg-ink p-4 text-cream">
            <p className="text-xs font-semibold text-lime">Café Mocha · Chandanagar</p>
            <p className="mt-1 text-xl font-extrabold leading-tight">Free coffee with lunch</p>
            <p className="mt-2 text-xs text-cream/80">
              Shared by <span className="font-bold text-cream">@foodieraj</span>
            </p>
          </div>
          <div className="mt-4 rounded-2xl bg-paper p-4 text-center shadow-card">
            <p className="text-xs font-semibold text-muted">Your one-time code</p>
            <p className="mt-1 font-mono text-2xl font-extrabold tracking-widest">NXB-7K4Q9M</p>
            <p className="mt-2 text-xs text-muted">Show this at checkout · valid 72 hours</p>
          </div>
        </div>
      </div>
      <div className="absolute -bottom-6 -right-2 flex items-center gap-2 rounded-2xl bg-paper px-4 py-3 shadow-card ring-1 ring-line sm:-right-10">
        <span className="grid size-8 place-items-center rounded-full bg-coral text-paper">
          <PinIcon size={18} />
        </span>
        <span className="text-sm">
          <span className="block font-bold">Bill B-1001 · ₹600</span>
          <span className="text-muted">Verified, no refund</span>
        </span>
      </div>
    </div>
  );
}

export function CtaBand({
  title,
  text,
  children,
}: {
  title: ReactNode;
  text: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="mx-auto max-w-6xl px-5 pb-20">
      <div className="rounded-[var(--radius-card)] bg-lime px-6 py-10 sm:px-12">
        <h2 className="max-w-2xl text-3xl font-extrabold leading-tight tracking-tight">{title}</h2>
        <p className="mt-3 max-w-2xl text-lg">{text}</p>
        <div className="mt-6 flex flex-wrap gap-3">{children}</div>
      </div>
    </section>
  );
}

export function RoleCtas() {
  return (
    <>
      <ButtonLink to="/signup?as=business">I'm a business</ButtonLink>
      <ButtonLink to="/signup?as=influencer" variant="accent">
        I'm an influencer
      </ButtonLink>
    </>
  );
}
