import { useState } from "react";
import { Link, useParams } from "react-router";

import {
  Alert,
  Badge,
  Button,
  ButtonLink,
  Card,
  CardHeader,
  ConfirmDialog,
  EmptyState,
  PageHeader,
  QueryState,
  StatusBadge,
  useToast,
} from "@/components/ui";
import { TeamLink } from "@/features/admin/TeamLink";
import {
  BLOCK_REASONS,
  type CampaignAction,
  useCampaign,
  useCampaignAction,
  useCampaignBase,
  useCampaignDeals,
} from "@/features/campaigns/api";
import { DealRow } from "@/features/deals/DealRow";
import { BusinessResults } from "@/features/reports/BusinessResults";
import { errorMessage } from "@/lib/api";
import { formatBps, formatDate, formatINR } from "@/lib/format";
import type { Campaign } from "@/lib/types";

const ACTIONS: Record<CampaignAction, { label: string; confirm: string; danger?: boolean }> = {
  launch: { label: "Launch", confirm: "Launch this campaign? Accepted influencers' offer pages start issuing codes." },
  pause: { label: "Pause", confirm: "Pause code issuing? Codes already issued can still be redeemed." },
  resume: { label: "Resume", confirm: "Resume issuing codes?" },
  complete: {
    label: "Complete",
    confirm: "Mark this campaign complete? Live offer links stop issuing codes and open proposals are withdrawn.",
  },
  cancel: {
    label: "Cancel campaign",
    confirm: "Cancel this campaign? Offer links stop issuing codes and open proposals are withdrawn.",
    danger: true,
  },
};

function availableActions(c: Campaign): CampaignAction[] {
  switch (c.status) {
    case "draft":
      return ["launch", "cancel"];
    case "active":
      return ["pause", "complete", "cancel"];
    case "paused":
      return ["resume", "complete", "cancel"];
    default:
      return [];
  }
}

function Detail({ label, children, className }: { label: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={className}>
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="font-semibold">{children}</dd>
    </div>
  );
}

export default function CampaignDetailPage() {
  const { id = "" } = useParams();
  const base = useCampaignBase();
  const campaign = useCampaign(id);
  const deals = useCampaignDeals(id);
  const act = useCampaignAction(id);
  const toast = useToast();
  const [pending, setPending] = useState<CampaignAction | null>(null);

  return (
    <QueryState query={campaign}>
      {(c) => {
        const closed = c.status === "completed" || c.status === "cancelled";
        return (
          <>
            <Link to={base} className="mb-3 inline-block text-sm font-semibold text-forest hover:underline">
              ← Campaigns
            </Link>
            <PageHeader
              eyebrow={
                <span className="flex items-center gap-2">
                  <TeamLink to={`/admin/businesses/${c.business_id}`}>{c.business_name}</TeamLink>{" "}
                  {c.is_managed && <Badge tone="dark">Managed by NextBanyan</Badge>}
                </span>
              }
              title={c.title}
              description={c.offer_text}
              action={
                <>
                  <StatusBadge status={c.status} />
                  {!closed && (
                    <ButtonLink to={`${base}/${c.id}/edit`} variant="secondary" size="sm">
                      Edit
                    </ButtonLink>
                  )}
                  {availableActions(c).map((a) => (
                    <Button
                      key={a}
                      size="sm"
                      variant={a === "launch" || a === "resume" ? "primary" : ACTIONS[a].danger ? "danger" : "secondary"}
                      onClick={() => setPending(a)}
                    >
                      {ACTIONS[a].label}
                    </Button>
                  ))}
                </>
              }
            />
            {!c.can_issue_codes && c.issue_block_reason && (
              <div className="mb-5">
                <Alert tone={c.status === "draft" ? "info" : "warn"}>
                  {BLOCK_REASONS[c.issue_block_reason] ?? "Codes can't be issued right now."}
                </Alert>
              </div>
            )}
            <div className="grid gap-5 lg:grid-cols-[1.4fr_1fr]">
              <Card>
                <CardHeader
                  title="Influencers"
                  description="Invite influencers, then track proposals and live offer links."
                  action={
                    !closed && (
                      <ButtonLink to={`${base}/${c.id}/find`} size="sm">
                        Find influencers
                      </ButtonLink>
                    )
                  }
                />
                <QueryState query={deals}>
                  {(list) =>
                    list.length === 0 ? (
                      <EmptyState
                        title="No influencers yet"
                        description="NextBanyan ranks influencers by how many of their followers live in your target areas."
                        action={
                          !closed && (
                            <ButtonLink to={`${base}/${c.id}/find`} size="sm">
                              Find influencers
                            </ButtonLink>
                          )
                        }
                      />
                    ) : (
                      <ul className="-mx-5 divide-y divide-line">
                        {list.map((d) => (
                          <DealRow key={d.id} deal={d} perspective="business" />
                        ))}
                      </ul>
                    )
                  }
                </QueryState>
              </Card>
              <Card>
                <CardHeader title="Details" />
                <dl className="grid grid-cols-2 gap-4">
                  <Detail label="Commission">{formatBps(c.default_commission_bps)}</Detail>
                  <Detail label="Budget">{formatINR(c.budget_paise)}</Detail>
                  <Detail label="Minimum bill">{c.min_bill_paise ? formatINR(c.min_bill_paise) : "None"}</Detail>
                  <Detail label="Max redemptions">{c.max_redemptions ?? "No limit"}</Detail>
                  <Detail label="Starts">{formatDate(c.starts_at)}</Detail>
                  <Detail label="Ends">{formatDate(c.ends_at)}</Detail>
                  <Detail label="Codes expire after">{c.code_expiry_hours} hours</Detail>
                  <Detail label="Refund window">{c.refund_window_days} days</Detail>
                  <Detail className="col-span-2" label="Audience">
                    {[
                      c.target_localities.map((l) => l.name).join(", ") || "Anywhere",
                      c.target_city.name,
                      c.target_age_brackets.length ? `ages ${c.target_age_brackets.join(", ")}` : null,
                      c.niches.length ? c.niches.join(", ") : null,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </Detail>
                  <Detail className="col-span-2" label="Redeem at">
                    {c.branches.map((b) => `${b.name} (${b.locality_name})`).join(", ")}
                  </Detail>
                  <Detail className="col-span-2" label="Phone number">
                    {c.require_phone ? "Required to get a code" : "Not asked"}
                  </Detail>
                  {c.terms && (
                    <Detail className="col-span-2" label="Terms">
                      <span className="whitespace-pre-line font-normal">{c.terms}</span>
                    </Detail>
                  )}
                </dl>
                <p className="mt-5 rounded-2xl bg-cream px-4 py-3 text-sm text-muted">
                  NextBanyan's fee for this campaign: {formatINR(c.double_fee_per_bill_paise)} per verified bill
                  {c.double_fee_cap_paise != null && `, capped at ${formatINR(c.double_fee_cap_paise)}`}. Branches on a
                  subscription plan pay no per-bill fee.
                </p>
              </Card>
            </div>
            {c.status !== "draft" && (
              <section className="mt-5" aria-label="Campaign results">
                <BusinessResults scope={{ campaignId: c.id }} />
              </section>
            )}
            <ConfirmDialog
              open={pending != null}
              title={pending ? `${ACTIONS[pending].label}?` : ""}
              confirmLabel={pending ? ACTIONS[pending].label : "Confirm"}
              danger={pending ? ACTIONS[pending].danger : false}
              loading={act.isPending}
              onCancel={() => setPending(null)}
              onConfirm={() =>
                pending &&
                act.mutate(pending, {
                  onSuccess: () => {
                    toast.success("Campaign updated.");
                    setPending(null);
                  },
                  onError: (err) => {
                    toast.error(errorMessage(err));
                    setPending(null);
                  },
                })
              }
            >
              {pending && ACTIONS[pending].confirm}
            </ConfirmDialog>
          </>
        );
      }}
    </QueryState>
  );
}
