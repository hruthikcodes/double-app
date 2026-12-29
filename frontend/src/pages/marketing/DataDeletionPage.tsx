import { Link, useSearchParams } from "react-router";

import { MarketingLayout } from "@/components/layout/MarketingLayout";

/** Meta shows people this address after they ask it to have an app delete their Instagram data. */
export default function DataDeletionPage() {
  const [params] = useSearchParams();
  const code = params.get("code");
  return (
    <MarketingLayout>
      <section className="mx-auto max-w-2xl px-5 py-12 sm:py-16">
        <h1 className="text-4xl font-extrabold leading-tight tracking-tight">Your Instagram data</h1>
        {code && /^[A-Z0-9]{1,20}$/.test(code) && (
          <div role="status" className="mt-6 rounded-[var(--radius-card)] bg-mint p-5">
            <p className="font-bold">We have your request to delete it.</p>
            <p className="mt-1">
              If this Instagram account was connected to NextBanyan, it's disconnected now and everything listed below is
              deleted. Your code is <span className="font-mono font-bold">{code}</span>: mention it if you write to us about this.
            </p>
          </div>
        )}
        <h2 className="mt-8 text-lg font-bold">What a deletion covers</h2>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          <li>Our access to your Instagram account, and its name and ids.</li>
          <li>The views, reach, shares and likes we read from your posts.</li>
        </ul>
        <p className="mt-3 text-muted">
          Our backups are overwritten within 7 days. Your NextBanyan profile, with the handle and follower count brands see,
          is a separate account and stays.
        </p>
        <h2 className="mt-8 text-lg font-bold">Only want to disconnect?</h2>
        <p className="mt-2">
          Press Disconnect on your{" "}
          <Link to="/app/profile" className="font-semibold text-forest underline">
            NextBanyan profile
          </Link>
          , or remove NextBanyan in Instagram under Settings, Website permissions, Apps and websites. We lose access at once.
          Results that already arrived stay in the brand's campaign report. We also keep the account's id, only so that a
          deletion request still works later.
        </p>
        <h2 className="mt-8 text-lg font-bold">Want everything gone?</h2>
        <p className="mt-2">
          To have those results or your whole NextBanyan account deleted,{" "}
          <Link to="/contact" className="font-semibold text-forest underline">
            write to us
          </Link>{" "}
          from the email address you log in with.
        </p>
      </section>
    </MarketingLayout>
  );
}
