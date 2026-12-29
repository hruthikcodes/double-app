import { Link, useParams } from "react-router";

import { Logo } from "@/components/Logo";
import { Alert, Badge, ButtonLink, PageSpinner } from "@/components/ui";
import { PortfolioGrid } from "@/features/influencer/PortfolioEditor";
import { usePublicInfluencer } from "@/features/reports/api";
import { ApiError } from "@/lib/api";
import { formatNumber } from "@/lib/format";
import { useDocumentTitle } from "@/lib/useDocumentTitle";

function Shell({ tagline = "Verified sales record", children }: { tagline?: string; children: React.ReactNode }) {
  return (
    <div className="min-h-dvh bg-cream">
      <header className="mx-auto flex max-w-2xl items-center justify-between px-5 pt-5">
        <Link to="/" aria-label="NextBanyan home">
          <Logo className="h-7" />
        </Link>
        <span className="text-xs font-semibold text-muted">{tagline}</span>
      </header>
      <main id="main" className="mx-auto max-w-2xl px-5 pb-12 pt-6">
        {children}
      </main>
    </div>
  );
}

function RecordStat({ value, label }: { value: string; label: string }) {
  return (
    <div className="rounded-2xl bg-cream px-4 py-3">
      <dd className="text-2xl font-extrabold tracking-tight">{value}</dd>
      <dt className="text-sm text-muted">{label}</dt>
    </div>
  );
}

/** `/i/:handle` — a creator's public profile: verified record (designers: portfolio), never earnings. */
export default function PublicProfilePage() {
  const { handle = "" } = useParams();
  const profile = usePublicInfluencer(handle);
  useDocumentTitle(profile.data ? `${profile.data.display_name} (@${profile.data.handle})` : `@${handle}`);

  if (profile.isPending) return <PageSpinner />;
  if (profile.isError) {
    const missing = profile.error instanceof ApiError && profile.error.status === 404;
    return (
      <Shell>
        <div className="rounded-[var(--radius-card)] bg-paper p-8 text-center shadow-card">
          <h1 className="text-2xl font-extrabold">{missing ? "Profile not found" : "Couldn't load this profile"}</h1>
          <p className="mt-2 text-muted">
            {missing ? "This creator isn't on NextBanyan yet, or their profile is still being verified." : "Please try again in a moment."}
          </p>
          <ButtonLink to="/" variant="secondary" className="mt-5">
            Go to NextBanyan
          </ButtonLink>
        </div>
      </Shell>
    );
  }

  const p = profile.data;
  const r = p.record;
  const isDesigner = p.account_type === "designer";
  return (
    <Shell tagline={isDesigner ? "Verified meme designer" : undefined}>
      {!p.verified && (
        <div className="mb-4">
          <Alert tone="warn" title="Preview">
            Only you and the NextBanyan team can see this page until your profile is verified.
          </Alert>
        </div>
      )}
      <section className="rounded-[var(--radius-card)] bg-ink p-6 text-cream shadow-card sm:p-8">
        <div className="flex items-center gap-4">
          {p.avatar_url ? (
            <img src={p.avatar_url} alt="" className="size-16 rounded-full object-cover ring-2 ring-lime" />
          ) : (
            <span aria-hidden className="grid size-16 place-items-center rounded-full bg-lime text-2xl font-extrabold text-ink">
              {p.display_name.charAt(0).toUpperCase()}
            </span>
          )}
          <div className="min-w-0">
            <h1 className="text-2xl font-extrabold leading-tight tracking-tight">{p.display_name}</h1>
            <p className="text-cream/80">
              @{p.handle} · {isDesigner ? "meme designer" : `${formatNumber(p.follower_count)} followers`}
              {p.home_city && ` · ${p.home_city}`}
            </p>
          </div>
        </div>
        <div className="mt-4 flex flex-wrap gap-2">
          {p.verified && <Badge tone="lime">Verified by NextBanyan</Badge>}
          {p.niches.map((n) => (
            <Badge key={n} tone="dark" className="capitalize">
              {n}
            </Badge>
          ))}
        </div>
        {p.bio && <p className="mt-4 whitespace-pre-line text-cream/90">{p.bio}</p>}
        {p.profile_url && (
          <a href={p.profile_url} target="_blank" rel="noopener noreferrer nofollow" className="mt-4 inline-block font-semibold text-lime underline-offset-4 hover:underline">
            See @{p.handle} on {p.platform === "youtube" ? "YouTube" : p.platform === "instagram" ? "Instagram" : "their channel"} ↗
          </a>
        )}
      </section>

      {isDesigner && (
        <section className="mt-5 rounded-[var(--radius-card)] bg-paper p-6 shadow-card sm:p-8" aria-labelledby="work">
          <h2 id="work" className="text-lg font-bold">
            Work
          </h2>
          <p className="mb-4 text-sm text-muted">
            {r.launch_posts_delivered > 0
              ? `${formatNumber(r.launch_posts_delivered)} ${r.launch_posts_delivered === 1 ? "design" : "designs"} approved by brands on NextBanyan.`
              : "Checked by the NextBanyan team."}
          </p>
          {p.portfolio.length > 0 ? (
            <PortfolioGrid profileId={p.id} imageIds={p.portfolio} handle={p.handle} />
          ) : (
            <p className="text-sm text-muted">No work to show yet.</p>
          )}
        </section>
      )}

      {!isDesigner && (
        <section className="mt-5 rounded-[var(--radius-card)] bg-paper p-6 shadow-card sm:p-8" aria-labelledby="record">
          <h2 id="record" className="text-lg font-bold">
            Verified sales record
          </h2>
          <p className="text-sm text-muted">Counted by NextBanyan from bills checked for duplicates and refunds.</p>
          <dl className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <RecordStat value={formatNumber(r.verified_bills)} label="Verified bills" />
            <RecordStat value={formatNumber(r.campaigns_completed)} label="Campaigns completed" />
            <RecordStat value={formatNumber(r.businesses_worked_with)} label={r.businesses_worked_with === 1 ? "Business worked with" : "Businesses worked with"} />
          </dl>
          {r.areas_reached.length > 0 && (
            <>
              <h3 className="mt-6 text-sm font-bold">Areas reached</h3>
              <ul className="mt-2 flex flex-wrap gap-2">
                {r.areas_reached.map((a) => (
                  <li key={a} className="rounded-full bg-mint px-3 py-1 text-sm font-semibold text-ink">
                    {a}
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>
      )}

      <section className="mt-5 rounded-[var(--radius-card)] bg-lime p-6 text-ink sm:p-8">
        <h2 className="text-lg font-extrabold">{isDesigner ? `Work with @${p.handle}` : `Run a local offer with @${p.handle}`}</h2>
        <p className="mt-1">
          {isDesigner
            ? "Brands on NextBanyan book designers and pages together in one launch campaign, and pay only for designs they approve."
            : "Businesses on NextBanyan invite creators whose followers live near them, and pay only on verified sales."}
        </p>
        <ButtonLink to={isDesigner ? "/launch" : "/signup?as=business"} className="mt-4">
          {isDesigner ? "See launch campaigns" : "I'm a business"}
        </ButtonLink>
      </section>
    </Shell>
  );
}
