import { QRCodeSVG } from "qrcode.react";
import { useState } from "react";
import { Link, useParams } from "react-router";

import { PinIcon } from "@/components/icons";
import { Logo } from "@/components/Logo";
import { Alert, Button, PageSpinner, TextField } from "@/components/ui";
import { forgetCode, loadStoredCode, storeCode, useCodeStatus, useIssueCode, useOffer } from "@/features/offers/api";
import { ApiError, errorMessage } from "@/lib/api";
import { formatDate, formatDateTime, formatINR } from "@/lib/format";
import type { Offer } from "@/lib/types";
import { useDocumentTitle } from "@/lib/useDocumentTitle";

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-dvh bg-cream">
      <header className="mx-auto flex max-w-md items-center justify-between px-5 pt-5">
        <Link to="/" aria-label="NextBanyan home">
          <Logo className="h-7" />
        </Link>
        <span className="text-xs font-semibold text-muted">Verified local offer</span>
      </header>
      <main id="main" className="mx-auto max-w-md px-5 pb-10 pt-4">
        {children}
      </main>
    </div>
  );
}

function OfferHeader({ offer }: { offer: Offer }) {
  return (
    <section className="rounded-[var(--radius-card)] bg-ink p-6 text-cream shadow-card">
      <p className="text-sm font-semibold text-lime">{offer.business.name}</p>
      <h1 className="mt-1 text-3xl font-extrabold leading-tight tracking-tight">{offer.offer_text}</h1>
      <p className="mt-3 text-sm text-cream/80">
        Shared by <span className="font-bold text-cream">@{offer.influencer.handle}</span>
      </p>
      <ul className="mt-4 flex flex-col gap-2">
        {offer.branches.map((b) => (
          <li key={`${b.name}-${b.address}`} className="flex gap-2 text-sm">
            <PinIcon size={18} className="mt-0.5 shrink-0 text-coral" />
            <span>
              <span className="font-semibold">{b.locality_name}</span>, {b.city_name}
              <span className="block text-cream/70">{b.address}</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Terms({ offer }: { offer: Offer }) {
  return (
    <section className="mt-5 rounded-[var(--radius-card)] bg-paper p-5 text-sm shadow-card">
      <h2 className="font-bold">Good to know</h2>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-muted">
        <li>Your code is valid for {offer.code_expiry_hours} hours (offer ends {formatDate(offer.ends_at)}).</li>
        <li>One code per visit. Show it at checkout before you pay.</li>
        {offer.min_bill_paise != null && offer.min_bill_paise > 0 && <li>Minimum bill {formatINR(offer.min_bill_paise)}.</li>}
        {offer.terms && <li className="whitespace-pre-line">{offer.terms}</li>}
      </ul>
    </section>
  );
}

function CodeCard({ slug, code, expiresAt, onReset }: { slug: string; code: string; expiresAt: string; onReset: () => void }) {
  const status = useCodeStatus(slug, code);
  const current = status.data?.status ?? (new Date(expiresAt) <= new Date() ? "expired" : "issued");
  if (current === "redeemed" || current === "expired" || current === "void") {
    return (
      <section className="mt-5 rounded-[var(--radius-card)] bg-paper p-6 text-center shadow-card">
        <p className="font-mono text-2xl font-bold tracking-widest text-muted line-through">{code}</p>
        <p className="mt-2 font-semibold">
          {current === "redeemed"
            ? `This code was used${status.data?.redeemed_at ? ` on ${formatDateTime(status.data.redeemed_at)}` : ""}.`
            : "This code has expired."}
        </p>
        <Button className="mt-4" onClick={onReset}>
          Get a new code
        </Button>
      </section>
    );
  }
  return (
    <section
      aria-live="polite"
      className="mt-5 rounded-[var(--radius-card)] border-2 border-lime bg-paper p-6 text-center shadow-card"
    >
      <p className="text-sm font-semibold text-forest">Your one-time code</p>
      <p className="mt-2 select-all font-mono text-4xl font-extrabold tracking-[0.12em] text-ink">{code}</p>
      <div className="mx-auto mt-5 w-fit rounded-2xl bg-white p-3 ring-1 ring-line">
        <QRCodeSVG value={code} size={176} level="M" title={`QR code for ${code}`} />
      </div>
      <p className="mt-5 text-lg font-bold">Show this at checkout</p>
      <p className="text-sm text-muted">Valid until {formatDateTime(expiresAt)}</p>
    </section>
  );
}

export default function OfferPage() {
  const { slug = "" } = useParams();
  const offer = useOffer(slug);
  const issue = useIssueCode(slug);
  useDocumentTitle(offer.data ? `${offer.data.offer_text} at ${offer.data.business.name}` : "Offer");
  const [stored, setStored] = useState(() => loadStoredCode(slug));
  const [phone, setPhone] = useState("");

  if (offer.isPending) return <PageSpinner />;
  if (offer.isError) {
    const missing = offer.error instanceof ApiError && offer.error.status === 404;
    return (
      <Shell>
        <section className="rounded-[var(--radius-card)] bg-paper p-6 text-center shadow-card">
          <h1 className="text-2xl font-extrabold">{missing ? "Offer not found" : "Something went wrong"}</h1>
          <p className="mt-2 text-muted">
            {missing ? "Check the link in the creator's bio and try again." : errorMessage(offer.error)}
          </p>
        </section>
      </Shell>
    );
  }
  const o = offer.data;
  const hasLiveStoredCode = stored && new Date(stored.expires_at) > new Date();

  if (!o.available && !hasLiveStoredCode) {
    return (
      <Shell>
        <section className="rounded-[var(--radius-card)] bg-paper p-6 text-center shadow-card">
          <p className="text-sm font-semibold text-forest">{o.business.name}</p>
          <h1 className="mt-1 text-2xl font-extrabold">{o.message ?? "This offer has ended"}</h1>
          <p className="mt-2 text-muted">
            Thanks for checking it out. Follow <span className="font-semibold text-ink">@{o.influencer.handle}</span> for the
            next one.
          </p>
        </section>
      </Shell>
    );
  }

  const issueError = issue.error instanceof ApiError ? issue.error : null;
  const phoneError =
    issueError && (issueError.code === "invalid_phone" || issueError.code === "phone_required") ? issueError.message : undefined;

  return (
    <Shell>
      <OfferHeader offer={o} />
      {stored ? (
        <CodeCard
          slug={slug}
          code={stored.code}
          expiresAt={stored.expires_at}
          onReset={() => {
            forgetCode(slug);
            setStored(null);
            issue.reset();
          }}
        />
      ) : (
        <form
          className="mt-5 rounded-[var(--radius-card)] bg-paper p-6 shadow-card"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            issue.mutate(o.require_phone ? phone : null, {
              onSuccess: (code) => {
                storeCode(slug, code);
                setStored({ code: code.code, expires_at: code.expires_at, issued_at: code.issued_at });
              },
            });
          }}
        >
          {o.require_phone && (
            <div className="mb-4">
              <TextField
                label="Mobile number"
                type="tel"
                inputMode="numeric"
                autoComplete="tel-national"
                prefix="+91"
                placeholder="98765 43210"
                hint="We store only a scrambled (hashed) form to stop repeat codes."
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                error={phoneError}
              />
            </div>
          )}
          {issue.isError && !phoneError && (
            <div className="mb-4">
              <Alert tone="error">{errorMessage(issue.error)}</Alert>
            </div>
          )}
          <Button type="submit" size="lg" block loading={issue.isPending} variant="accent">
            Get my code
          </Button>
          <p className="mt-3 text-center text-xs text-muted">Free. No app or account needed.</p>
        </form>
      )}
      <Terms offer={o} />
      <p className="mt-6 text-center text-xs text-muted">
        Powered by <Link to="/" className="font-semibold text-forest underline">NextBanyan</Link>: local offers from creators you follow.
      </p>
    </Shell>
  );
}
