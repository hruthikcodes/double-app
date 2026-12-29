import clsx from "clsx";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { Alert, Badge, Button, Card, EmptyState, PageHeader, QueryState, SelectField, useToast } from "@/components/ui";
import { useMe } from "@/features/auth/api";
import {
  BOOKING_STATUS_TEXT,
  useInvite,
  useLaunchBase,
  useLaunchCampaign,
  useLineMatches,
  usePageGroups,
} from "@/features/launch/api";
import { portfolioUrl } from "@/features/influencer/api";
import { errorMessage } from "@/lib/api";
import { formatINR, formatNumber } from "@/lib/format";
import type { InviteResult, LaunchMatch } from "@/lib/types";

function compact(n: number | null): string {
  if (n == null) return "—";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1).replace(/\.0$/, "")}M`;
  if (n >= 1_000) return `${Math.round(n / 1_000)}K`;
  return String(n);
}

function MatchCard({ m, checked, disabled, onToggle }: { m: LaunchMatch; checked: boolean; disabled: boolean; onToggle: () => void }) {
  const isDesign = m.account_type === "designer";
  return (
    <li>
      <label
        className={clsx(
          "flex gap-4 rounded-2xl border p-4 transition-colors",
          disabled ? "border-line bg-cream/60" : checked ? "cursor-pointer border-ink bg-lime-soft" : "cursor-pointer border-line bg-paper hover:bg-mint/40",
        )}
      >
        <input type="checkbox" className="mt-1 h-5 w-5 shrink-0 accent-forest" checked={checked} disabled={disabled} onChange={onToggle} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p className="font-bold">
              {m.display_name} <span className="font-normal text-muted">@{m.handle}</span>
            </p>
            <p className="text-2xl font-extrabold tabular-nums text-forest" aria-label={`Match score ${m.score} out of 100`}>
              {Math.round(m.score)}
              <span className="text-sm font-semibold text-muted">/100</span>
            </p>
          </div>
          <p className="mt-1 text-sm">{m.explanation}</p>
          {m.portfolio.length > 0 && (
            <ul className="mt-3 grid grid-cols-4 gap-2 sm:grid-cols-6">
              {m.portfolio.map((imageId, i) => (
                <li key={imageId}>
                  <img
                    src={portfolioUrl(m.influencer_id, imageId)}
                    alt={`Work by @${m.handle}, piece ${i + 1}`}
                    loading="lazy"
                    className="aspect-square w-full rounded-xl border border-line object-cover"
                  />
                </li>
              ))}
            </ul>
          )}
          <div className="mt-2 flex flex-wrap gap-2 text-xs">
            {isDesign ? (
              <a href={`/i/${m.handle}`} target="_blank" rel="noreferrer" className="font-semibold text-forest underline">
                See their profile
              </a>
            ) : (
              <>
                <Badge>{formatNumber(m.follower_count)} followers</Badge>
                <Badge tone={m.reach_verified ? "green" : "neutral"}>
                  reach {compact(m.median_reach)} {m.reach_verified ? "confirmed" : "self-reported"}
                </Badge>
                {m.rate_post_paise != null && <Badge>usually {formatINR(m.rate_post_paise)}</Badge>}
              </>
            )}
            {m.booking_status && <Badge tone="warn">{BOOKING_STATUS_TEXT[m.booking_status]}</Badge>}
          </div>
        </div>
      </label>
    </li>
  );
}

export default function LaunchFindPagesPage() {
  const { id = "", lineId = "" } = useParams();
  const me = useMe();
  const isAdmin = me.data?.user.role === "admin";
  const base = useLaunchBase();
  const navigate = useNavigate();
  const toast = useToast();
  const campaign = useLaunchCampaign(id);
  const matches = useLineMatches(id, lineId);
  const groups = usePageGroups(isAdmin ? campaign.data?.business_id : undefined, !isAdmin || !!campaign.data);
  const invite = useInvite(id);
  const [picked, setPicked] = useState<string[]>([]);
  const [result, setResult] = useState<InviteResult | null>(null);
  const [groupId, setGroupId] = useState("");

  const done = (r: InviteResult) => {
    setResult(r);
    setPicked([]);
    if (r.invited) toast.success(`${r.invited} offer${r.invited === 1 ? "" : "s"} sent.`);
    if (!r.skipped.length) navigate(`${base}/${id}`);
  };

  return (
    <QueryState query={campaign}>
      {(c) => {
        const line = c.lines.find((l) => l.id === lineId);
        const wave = c.waves.find((w) => w.id === line?.wave_id);
        if (!line || !wave) return <Alert tone="error">This line isn't part of the campaign.</Alert>;
        const slots = line.open_slots;
        const isDesign = line.account_type === "designer";
        return (
          <>
            <Link to={`${base}/${id}`} className="mb-3 inline-block text-sm font-semibold text-forest hover:underline">
              ← {c.title}
            </Link>
            <PageHeader
              eyebrow={wave.name}
              title={`Find ${line.label.toLowerCase()}`}
              description={`Ranked by ${isDesign ? "delivery record, price and portfolio" : "audience in your target area and ages, reach, shares, delivery record and price"}. ${formatNumber(slots)} open slot${slots === 1 ? "" : "s"} at ${formatINR(line.base_paise)}${line.bonus_paise ? ` + ${formatINR(line.bonus_paise)} bonus` : ""}.`}
            />
            {c.status !== "active" && (
              <div className="mb-4">
                <Alert tone="warn">Launch the campaign before sending offers.</Alert>
              </div>
            )}
            {result && result.skipped.length > 0 && (
              <div className="mb-4">
                <Alert tone="warn" title={`${result.invited} sent, ${result.skipped.length} skipped`}>
                  <ul className="list-disc pl-5">
                    {result.skipped.map((s) => (
                      <li key={s.influencer_id}>
                        @{s.handle ?? "page"}: {s.reason}
                      </li>
                    ))}
                  </ul>
                </Alert>
              </div>
            )}
            {!isDesign && (groups.data?.length ?? 0) > 0 && c.status === "active" && (
              <Card className="mb-5">
                <form
                  className="flex flex-wrap items-end gap-3"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (!groupId) return;
                    invite.mutate({ lineId, group_id: groupId }, { onSuccess: done, onError: (err) => toast.error(errorMessage(err)) });
                  }}
                >
                  <SelectField label="Book a saved group again" className="min-w-56 flex-1" value={groupId} onChange={(e) => setGroupId(e.target.value)}>
                    <option value="">Choose a group</option>
                    {groups.data?.map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.name} ({g.pages.length} pages)
                      </option>
                    ))}
                  </SelectField>
                  <Button type="submit" variant="secondary" disabled={!groupId} loading={invite.isPending && !!invite.variables?.group_id}>
                    Invite group
                  </Button>
                </form>
              </Card>
            )}
            <QueryState query={matches}>
              {(rows) =>
                rows.length === 0 ? (
                  <EmptyState
                    title={isDesign ? "No matching designers yet" : "No matching pages yet"}
                    description={`Only verified ${isDesign ? "designers whose account" : "pages whose owner"} is confirmed, in the right language and tone, can get offers. The NextBanyan team can onboard more.`}
                  />
                ) : (
                  <ul className="flex flex-col gap-3 pb-24">
                    {rows.map((m) => (
                      <MatchCard
                        key={m.influencer_id}
                        m={m}
                        checked={picked.includes(m.influencer_id)}
                        disabled={m.booking_id != null || c.status !== "active" || (!picked.includes(m.influencer_id) && picked.length >= slots)}
                        onToggle={() =>
                          setPicked((p) => (p.includes(m.influencer_id) ? p.filter((x) => x !== m.influencer_id) : [...p, m.influencer_id]))
                        }
                      />
                    ))}
                  </ul>
                )
              }
            </QueryState>
            {picked.length > 0 && (
              <div className="fixed inset-x-0 bottom-16 z-30 border-t border-line bg-paper/95 px-4 py-3 backdrop-blur md:bottom-0 md:pl-72">
                <div className="mx-auto flex max-w-6xl items-center justify-between gap-3">
                  <p className="text-sm">
                    <span className="font-bold">{picked.length}</span> of {slots} slots
                  </p>
                  <Button
                    loading={invite.isPending && !invite.variables?.group_id}
                    onClick={() => invite.mutate({ lineId, influencer_ids: picked }, { onSuccess: done, onError: (err) => toast.error(errorMessage(err)) })}
                  >
                    Send {picked.length} offer{picked.length === 1 ? "" : "s"}
                  </Button>
                </div>
              </div>
            )}
          </>
        );
      }}
    </QueryState>
  );
}
