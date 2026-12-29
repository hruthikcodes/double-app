import type { ReactNode } from "react";
import { Link } from "react-router";

import { Logo } from "@/components/Logo";
import { useDocumentTitle } from "@/lib/useDocumentTitle";

export function AuthLayout({ title, subtitle, children }: { title: string; subtitle?: ReactNode; children: ReactNode }) {
  useDocumentTitle(title);
  return (
    <div className="grid min-h-dvh lg:grid-cols-[1fr_1.1fr]">
      <aside className="relative hidden overflow-hidden bg-ink p-12 text-cream lg:flex lg:flex-col">
        <Link to="/" aria-label="NextBanyan home">
          <Logo tone="light" />
        </Link>
        <div className="my-auto max-w-md">
          <p className="mb-4 inline-block rounded-full bg-lime px-3 py-1 text-sm font-bold text-ink">From a Reel to a receipt</p>
          <h2 className="text-4xl font-extrabold leading-tight tracking-tight">
            Local influencers. Real customers. Sales both sides can see.
          </h2>
          <dl className="mt-10 grid max-w-sm grid-cols-3 gap-3 text-center">
            {[
              ["₹600", "bill"],
              ["₹60", "influencer"],
              ["₹30", "NextBanyan"],
            ].map(([v, l]) => (
              <div key={l} className="rounded-2xl bg-forest px-3 py-4">
                <dd className="text-xl font-extrabold text-lime">{v}</dd>
                <dt className="text-xs text-mint">{l}</dt>
              </div>
            ))}
          </dl>
        </div>
        <div aria-hidden="true" className="absolute -bottom-24 -right-24 h-72 w-72 rounded-full bg-lime/15" />
      </aside>
      <main id="main" className="flex flex-col px-5 py-6 sm:px-10">
        <Link to="/" className="lg:hidden" aria-label="NextBanyan home">
          <Logo />
        </Link>
        <div className="mx-auto my-auto w-full max-w-md py-10">
          <h1 className="text-3xl font-extrabold tracking-tight">{title}</h1>
          {subtitle && <p className="mt-2 text-muted">{subtitle}</p>}
          <div className="mt-8">{children}</div>
        </div>
      </main>
    </div>
  );
}
