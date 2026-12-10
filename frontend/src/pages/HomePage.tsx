import { Link } from "react-router";

import { Logo } from "@/components/Logo";

export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-5xl flex-col px-5 py-6">
      <header className="flex items-center justify-between">
        <Link to="/" aria-label="Double home">
          <Logo />
        </Link>
      </header>
      <section className="my-auto py-16">
        <p className="mb-4 inline-block rounded-full bg-mint px-3 py-1 text-sm font-semibold text-forest">
          From a Reel to a receipt
        </p>
        <h1 className="max-w-3xl text-4xl font-extrabold leading-tight tracking-tight sm:text-6xl">
          Double helps local businesses find influencers who reach the right customers.
        </h1>
        <p className="mt-5 max-w-2xl text-lg text-muted">
          Both sides can track sales linked to each promotion.
        </p>
        <div className="mt-8 flex flex-wrap gap-3">
          <span className="rounded-full bg-ink px-5 py-3 font-semibold text-cream">I'm a business</span>
          <span className="rounded-full bg-lime px-5 py-3 font-semibold text-ink">I'm an influencer</span>
        </div>
      </section>
    </main>
  );
}
