import { useState } from "react";
import { Link, useParams } from "react-router";

import { Alert, Button, Card, CardHeader, PageHeader, QueryState, StatusBadge, TextAreaField, useToast } from "@/components/ui";
import { useAdminInfluencer, useDecideOwnership, useDecideVerification } from "@/features/admin/api";
import { insightsUrl } from "@/features/influencer/api";
import { AudienceSummary } from "@/features/influencer/AudienceSummary";
import { PORTFOLIO_MIN, PortfolioGrid } from "@/features/influencer/PortfolioEditor";
import { errorMessage } from "@/lib/api";
import { formatDateTime, formatINR, formatNumber } from "@/lib/format";
import { accountTypeLabel, CONTENT_RATINGS, LANGUAGES } from "@/lib/types";

export default function AdminInfluencerPage() {
  const { id = "" } = useParams();
  const query = useAdminInfluencer(id);
  const decide = useDecideVerification(id);
  const ownership = useDecideOwnership(id);
  const toast = useToast();
  const [note, setNote] = useState("");

  return (
    <QueryState query={query}>
      {(p) => (
        <>
          <Link to="/admin/verification" className="mb-3 inline-block text-sm font-semibold text-forest hover:underline">
            ← Verification queue
          </Link>
          <PageHeader
            title={p.display_name}
            description={`@${p.handle} · ${p.user_full_name} · ${p.user_email}`}
            action={<StatusBadge status={p.verification_status} />}
          />
          <div className="grid gap-5 lg:grid-cols-[1.2fr_1fr]">
            <div className="flex flex-col gap-5">
              <Card>
                <CardHeader title="Profile" />
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <dt className="text-muted">Followers</dt>
                    <dd className="font-bold">{formatNumber(p.follower_count)}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Platform</dt>
                    <dd className="font-bold capitalize">{p.platform}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Topics</dt>
                    <dd className="font-bold capitalize">{p.niches.join(", ")}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Home city</dt>
                    <dd className="font-bold">{p.home_city?.name ?? "—"}</dd>
                  </div>
                  <div className="col-span-2">
                    <dt className="text-muted">Profile link</dt>
                    <dd className="truncate font-bold">
                      {p.profile_url ? (
                        <a href={p.profile_url} target="_blank" rel="noreferrer noopener" className="text-forest underline">
                          {p.profile_url}
                        </a>
                      ) : (
                        "—"
                      )}
                    </dd>
                  </div>
                  <div className="col-span-2">
                    <dt className="text-muted">Submitted</dt>
                    <dd className="font-bold">{formatDateTime(p.submitted_at)}</dd>
                  </div>
                </dl>
              </Card>
              <Card>
                <CardHeader
                  title="Details for Launch Campaigns"
                  description={p.account_type === "designer" ? "Self-reported." : "Self-reported; compare reach and shares with the screenshot."}
                />
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <dt className="text-muted">Account type</dt>
                    <dd className="font-bold">{accountTypeLabel(p.account_type)}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Languages</dt>
                    <dd className="font-bold">
                      {p.languages.map((l) => LANGUAGES.find((x) => x.value === l)?.label ?? l).join(", ") || "—"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted">Tone</dt>
                    <dd className="font-bold">{CONTENT_RATINGS.find((r) => r.value === p.content_rating)?.label}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Median reach · shares</dt>
                    <dd className="font-bold">
                      {formatNumber(p.median_reach)} · {formatNumber(p.avg_shares)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted">{p.account_type === "designer" ? "Price per design" : "Rates (post · story · reel)"}</dt>
                    <dd className="font-bold">
                      {formatINR(p.rate_post_paise)}
                      {p.account_type !== "designer" && ` · ${formatINR(p.rate_story_paise)} · ${formatINR(p.rate_reel_paise)}`}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted">UPI for payouts</dt>
                    <dd className="font-bold">{p.payout_upi ?? "—"}</dd>
                  </div>
                </dl>
              </Card>
              {p.account_type === "designer" ? (
                <Card>
                  <CardHeader
                    title={`Portfolio (${p.portfolio.length})`}
                    description={`At least ${PORTFOLIO_MIN} original pieces. Look for watermarks, copied memes, film stills without permission, and anything offensive.`}
                  />
                  {p.portfolio.length > 0 ? (
                    <PortfolioGrid profileId={p.id} imageIds={p.portfolio.map((i) => i.id)} handle={p.handle} />
                  ) : (
                    <Alert tone="warn">No work uploaded yet.</Alert>
                  )}
                </Card>
              ) : (
                <Card>
                  <CardHeader title="Audience the influencer entered" />
                  <AudienceSummary audience={p.audience} />
                </Card>
              )}
            </div>
            <div className="flex flex-col gap-5">
              {p.account_type !== "designer" && (
                <Card>
                  <CardHeader title="Insights screenshot" description="Compare it with the numbers on the left." />
                  {p.has_insights ? (
                    <a href={`${insightsUrl(p.id)}?v=${p.review_key}`} target="_blank" rel="noreferrer" className="block overflow-hidden rounded-2xl border border-line bg-cream">
                      <img src={`${insightsUrl(p.id)}?v=${p.review_key}`} alt={`Insights screenshot from @${p.handle}`} className="max-h-[32rem] w-full object-contain" />
                      <span className="block px-3 py-2 text-xs text-muted">Open full size</span>
                    </a>
                  ) : (
                    <Alert tone="warn">No screenshot uploaded yet.</Alert>
                  )}
                </Card>
              )}
              <Card>
                <CardHeader
                  title="Ownership check"
                  description="Open the profile and look for the code in the bio."
                />
                {p.instagram.username && (
                  <p className="mb-3 rounded-2xl bg-mint px-4 py-3 text-sm">
                    They logged in to Instagram as <span className="font-bold">@{p.instagram.username}</span>, so there's no code to
                    look for. Followers come from there, last read {formatDateTime(p.instagram.synced_at)}.
                  </p>
                )}
                <p className="mb-3 text-sm">
                  Code:{" "}
                  <code className="rounded-lg bg-cream px-2 py-1 font-mono font-bold">{p.ownership_code ?? "—"}</code>
                  {p.ownership_verified_at && <span className="ml-2 text-muted">confirmed {formatDateTime(p.ownership_verified_at)}</span>}
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant={p.ownership_verified_at ? "secondary" : "primary"}
                    loading={ownership.isPending && ownership.variables.verified}
                    onClick={() =>
                      ownership.mutate({ verified: true }, {
                        onSuccess: () => toast.success(`Confirmed: @${p.handle} is theirs.`),
                        onError: (err) => toast.error(errorMessage(err)),
                      })
                    }
                  >
                    Found it in the bio
                  </Button>
                  {p.ownership_verified_at && (
                    <Button
                      variant="danger"
                      loading={ownership.isPending && !ownership.variables.verified}
                      onClick={() => ownership.mutate({ verified: false }, { onSuccess: () => toast.success("Ownership check cleared.") })}
                    >
                      Clear
                    </Button>
                  )}
                </div>
              </Card>
              <Card>
                <CardHeader title="Decision" />
                {p.verification_note && (
                  <p className="mb-3 text-sm text-muted">
                    Last note: <span className="text-ink">{p.verification_note}</span>
                  </p>
                )}
                <TextAreaField
                  label={p.account_type === "designer" ? "Note to the designer" : "Note to the influencer"}
                  hint="Required when rejecting. Tell them exactly what to fix."
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
                {decide.isError && (
                  <div className="mt-3">
                    <Alert tone="error">{errorMessage(decide.error)}</Alert>
                  </div>
                )}
                <div className="mt-4 flex flex-wrap gap-2">
                  <Button
                    loading={decide.isPending && decide.variables?.status === "verified"}
                    onClick={() =>
                      decide.mutate(
                        { status: "verified", note: note || undefined },
                        { onSuccess: () => toast.success(`@${p.handle} is verified.`) },
                      )
                    }
                  >
                    Approve
                  </Button>
                  <Button
                    variant="danger"
                    disabled={!note.trim()}
                    loading={decide.isPending && decide.variables?.status === "rejected"}
                    onClick={() =>
                      decide.mutate({ status: "rejected", note }, { onSuccess: () => toast.success("Sent back with your note.") })
                    }
                  >
                    Reject
                  </Button>
                </div>
              </Card>
            </div>
          </div>
        </>
      )}
    </QueryState>
  );
}
