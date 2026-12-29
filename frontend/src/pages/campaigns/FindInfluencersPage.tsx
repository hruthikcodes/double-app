import clsx from "clsx";
import { useState } from "react";
import { Link, useParams } from "react-router";

import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  inputClasses,
  PageHeader,
  QueryState,
  StatusBadge,
} from "@/components/ui";
import { type MatchFilters, useCampaign, useCampaignBase, useMatches } from "@/features/campaigns/api";
import { InviteDialog } from "@/features/campaigns/InviteDialog";
import { DEAL_STATUS_TEXT } from "@/features/deals/api";
import { formatNumber } from "@/lib/format";
import { NICHES, type Campaign, type MatchResult, type Niche } from "@/lib/types";

const PARTS: { key: keyof MatchResult["breakdown"]; label: string; max: number }[] = [
  { key: "locality", label: "Target areas", max: 40 },
  { key: "age", label: "Age match", max: 25 },
  { key: "city", label: "City", max: 15 },
  { key: "niche", label: "Topic", max: 10 },
  { key: "performance", label: "Track record", max: 10 },
];

function ScoreRing({ score }: { score: number }) {
  return (
    <div className="flex flex-col items-center">
      <span className="text-3xl font-extrabold tabular-nums text-ink">{Math.round(score)}</span>
      <span className="text-xs font-semibold text-muted">/ 100</span>
    </div>
  );
}

function MatchCard({ m, rank, onInvite, closed }: { m: MatchResult; rank: number; onInvite: () => void; closed: boolean }) {
  const open = m.existing_deal && ["proposed", "countered", "accepted"].includes(m.existing_deal.status);
  return (
    <li>
      <Card className="flex flex-col gap-4">
        <div className="flex items-start gap-4">
          <span className="grid h-12 w-12 shrink-0 place-items-center rounded-full bg-mint text-lg font-bold uppercase text-forest" aria-hidden="true">
            {m.display_name.charAt(0)}
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-xs font-semibold text-muted">#{rank}</p>
            <p className="font-bold">
              {m.display_name} <span className="font-normal text-muted">@{m.handle}</span>
            </p>
            <p className="text-sm text-muted">
              {formatNumber(m.follower_count)} followers · {m.platform} · {m.niches.join(", ")}
            </p>
          </div>
          <ScoreRing score={m.score} />
        </div>
        <p className="rounded-2xl bg-cream px-4 py-3 text-sm">
          <span className="sr-only">Why: </span>
          {m.explanation}
        </p>
        <details className="text-sm">
          <summary className="cursor-pointer font-semibold text-forest">How the score adds up</summary>
          <ul className="mt-3 flex flex-col gap-2">
            {PARTS.map((p) => (
              <li key={p.key}>
                <div className="flex justify-between">
                  <span>{p.label}</span>
                  <span className="tabular-nums text-muted">
                    {m.breakdown[p.key].toFixed(1)} / {p.max}
                  </span>
                </div>
                <div className="mt-1 h-1.5 rounded-full bg-line" aria-hidden="true">
                  <div className="h-full rounded-full bg-forest" style={{ width: `${(m.breakdown[p.key] / p.max) * 100}%` }} />
                </div>
              </li>
            ))}
          </ul>
        </details>
        <div className="flex flex-wrap items-center justify-end gap-2">
          {m.existing_deal && (
            <Link to={`/app/deals/${m.existing_deal.id}`} className="mr-auto">
              <StatusBadge status={m.existing_deal.status} label={DEAL_STATUS_TEXT[m.existing_deal.status]} />
            </Link>
          )}
          {open ? (
            <Link to={`/app/deals/${m.existing_deal!.id}`} className="text-sm font-semibold text-forest hover:underline">
              View deal
            </Link>
          ) : (
            !closed && (
              <Button size="sm" onClick={onInvite}>
                {m.existing_deal ? "Invite again" : "Invite"}
              </Button>
            )
          )}
        </div>
      </Card>
    </li>
  );
}

function Results({ campaign }: { campaign: Campaign }) {
  const [filters, setFilters] = useState<MatchFilters>({ niche: "", min_followers: null, has_past_campaigns: "" });
  const [minFollowers, setMinFollowers] = useState("");
  const [inviting, setInviting] = useState<MatchResult | null>(null);
  const matches = useMatches(campaign.id, filters);
  const closed = campaign.status === "completed" || campaign.status === "cancelled";

  return (
    <>
      <form
        className="mb-5 flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          const n = Number(minFollowers.replace(/[,\s]/g, ""));
          setFilters((f) => ({ ...f, min_followers: minFollowers.trim() && Number.isFinite(n) ? n : null }));
        }}
      >
        <label className="flex flex-col gap-1 text-sm font-semibold">
          Topic
          <select
            className={clsx(inputClasses, "w-44")}
            value={filters.niche}
            onChange={(e) => setFilters((f) => ({ ...f, niche: e.target.value as Niche | "" }))}
          >
            <option value="">Any topic</option>
            {NICHES.map((n) => (
              <option key={n.value} value={n.value}>
                {n.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold">
          Past campaigns
          <select
            className={clsx(inputClasses, "w-44")}
            value={filters.has_past_campaigns}
            onChange={(e) => setFilters((f) => ({ ...f, has_past_campaigns: e.target.value as MatchFilters["has_past_campaigns"] }))}
          >
            <option value="">Anyone</option>
            <option value="true">Has done campaigns</option>
            <option value="false">New to NextBanyan</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold">
          Minimum followers
          <input
            className={clsx(inputClasses, "w-40")}
            inputMode="numeric"
            placeholder="e.g. 5000"
            value={minFollowers}
            onChange={(e) => setMinFollowers(e.target.value)}
          />
        </label>
        <Button type="submit" variant="secondary">
          Apply
        </Button>
      </form>
      <QueryState query={matches}>
        {(list) =>
          list.length === 0 ? (
            <EmptyState
              title="No matching influencers"
              description="Try removing a filter. Only verified influencers appear here."
            />
          ) : (
            <ul className={clsx("grid gap-4 md:grid-cols-2", matches.isFetching && "opacity-70")}>
              {list.map((m, i) => (
                <MatchCard key={m.influencer_id} m={m} rank={i + 1} closed={closed} onInvite={() => setInviting(m)} />
              ))}
            </ul>
          )
        }
      </QueryState>
      {inviting && <InviteDialog campaign={campaign} match={inviting} onClose={() => setInviting(null)} />}
    </>
  );
}

export default function FindInfluencersPage() {
  const { id = "" } = useParams();
  const base = useCampaignBase();
  const campaign = useCampaign(id);
  return (
    <QueryState query={campaign}>
      {(c) => (
        <>
          <Link to={`${base}/${c.id}`} className="mb-3 inline-block text-sm font-semibold text-forest hover:underline">
            ← {c.title}
          </Link>
          <PageHeader
            title="Find influencers"
            description={
              <>
                Ranked by followers in {c.target_localities.map((l) => l.name).join(", ") || c.target_city.name}
                {c.target_age_brackets.length > 0 && <>, ages {c.target_age_brackets.join(", ")}</>}
                {c.niches.length > 0 && <>, {c.niches.join(", ")}</>}.{" "}
                <Badge tone="lime">Score out of 100</Badge>
              </>
            }
          />
          {c.status === "draft" && (
            <div className="mb-5">
              <Alert tone="info">You can invite influencers now. Offer links start issuing codes once you launch the campaign.</Alert>
            </div>
          )}
          <Results campaign={c} />
        </>
      )}
    </QueryState>
  );
}
