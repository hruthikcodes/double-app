import { useState } from "react";
import { Link, useParams } from "react-router";

import {
  Alert,
  Badge,
  Button,
  Card,
  CardHeader,
  ConfirmDialog,
  CopyButton,
  PageHeader,
  QueryState,
  StatusBadge,
  TextAreaField,
  useToast,
} from "@/components/ui";
import { OpenCreatorButton } from "@/features/accounts/OpenAccountButton";
import { TeamLink } from "@/features/admin/TeamLink";
import { useMe } from "@/features/auth/api";
import { DEAL_STATUS_TEXT, type DealActionInput, useDeal, useDealAction } from "@/features/deals/api";
import { CounterDialog } from "@/features/deals/CounterDialog";
import { DealTimeline } from "@/features/deals/DealTimeline";
import { errorMessage } from "@/lib/api";
import { formatBps, formatDate, formatINR, formatNumber } from "@/lib/format";
import type { DealDetail } from "@/lib/types";

const DONE: Record<"accept" | "decline" | "withdraw" | "end", string> = {
  accept: "Deal accepted. The offer link is live.",
  decline: "Proposal declined.",
  withdraw: "Proposal withdrawn.",
  end: "Deal ended. The offer link no longer issues codes.",
};

const CONFIRM_LABEL: Record<keyof typeof DONE, string> = {
  accept: "Accept",
  decline: "Decline",
  withdraw: "Withdraw",
  end: "End deal",
};

type Pending = { action: Exclude<DealActionInput["action"], "counter">; title: string; body: string; danger?: boolean };

function caption(deal: DealDetail): string {
  const areas = deal.campaign.branch_areas.join(", ");
  return [
    `${deal.campaign.offer_text} at ${deal.campaign.business_name}${areas ? ` (${areas})` : ""}!`,
    "Tap the link in my bio to get your one-time code, then show it at checkout.",
    `Valid till ${formatDate(deal.campaign.ends_at)}. T&Cs apply. #ad`,
  ].join("\n");
}

function OfferLink({ deal, isInfluencer }: { deal: DealDetail; isInfluencer: boolean }) {
  if (!deal.offer_url) return null;
  const live = deal.status === "accepted";
  return (
    <Card className={live ? "border-2 border-lime" : undefined}>
      <CardHeader
        title={live ? "Offer link" : "Offer link (no longer issuing codes)"}
        description={
          isInfluencer
            ? "Put this link in your bio. Viewers tap it to get a one-time code."
            : "The influencer puts this in their bio. Each viewer gets a one-time code."
        }
      />
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <a
          href={deal.offer_url}
          target="_blank"
          rel="noreferrer"
          className="min-w-0 flex-1 break-all rounded-xl bg-cream px-4 py-3 font-mono text-sm text-forest underline-offset-2 hover:underline"
        >
          {deal.offer_url}
        </a>
        <CopyButton text={deal.offer_url} label={isInfluencer ? "Copy link for bio" : "Copy link"} variant="primary" size="md" />
      </div>
      {isInfluencer && live && (
        <div className="mt-5">
          <p className="mb-2 text-sm font-semibold">Ready-to-use caption</p>
          <pre className="whitespace-pre-wrap rounded-xl bg-cream px-4 py-3 font-sans text-sm">{caption(deal)}</pre>
          <div className="mt-2 flex justify-end">
            <CopyButton text={caption(deal)} label="Copy caption" />
          </div>
        </div>
      )}
    </Card>
  );
}

export default function DealDetailPage() {
  const { id = "" } = useParams();
  const me = useMe();
  const deal = useDeal(id);
  const action = useDealAction(id);
  const toast = useToast();
  const [pending, setPending] = useState<Pending | null>(null);
  const [note, setNote] = useState("");
  const [countering, setCountering] = useState(false);
  const role = me.data?.user.role;
  const side = role === "influencer" ? "influencer" : "business";

  function run(p: Pending) {
    action.mutate(
      { action: p.action, message: note.trim() || null },
      {
        onSuccess: () => {
          toast.success(DONE[p.action]);
          setPending(null);
          setNote("");
        },
        onError: (err) => toast.error(errorMessage(err)),
      },
    );
  }

  return (
    <QueryState query={deal}>
      {(d) => {
        const myTurn = d.awaiting === side;
        const buttons: { key: string; label: string; variant: "primary" | "secondary" | "danger"; onClick: () => void }[] = [];
        if (side === "influencer" && d.status === "proposed") {
          buttons.push(
            { key: "accept", label: "Accept", variant: "primary", onClick: () => setPending({ action: "accept", title: "Accept this deal?", body: `You'll earn ${formatBps(d.commission_bps)} of each verified bill. Your offer link goes live straight away.` }) },
            { key: "counter", label: "Suggest different terms", variant: "secondary", onClick: () => setCountering(true) },
            { key: "decline", label: "Decline", variant: "danger", onClick: () => setPending({ action: "decline", title: "Decline this proposal?", body: "The business will be told. You can add a short note.", danger: true }) },
          );
        }
        if (side === "business" && d.status === "countered") {
          buttons.push({ key: "accept", label: "Accept counter-offer", variant: "primary", onClick: () => setPending({ action: "accept", title: "Accept these terms?", body: `${formatBps(d.commission_bps)} commission${d.budget_paise != null ? `, budget ${formatINR(d.budget_paise)}` : ""}. The offer link goes live straight away.` }) });
        }
        if (side === "business" && (d.status === "proposed" || d.status === "countered")) {
          buttons.push({ key: "withdraw", label: "Withdraw", variant: "danger", onClick: () => setPending({ action: "withdraw", title: "Withdraw this proposal?", body: "The influencer will be told.", danger: true }) });
        }
        if (side === "business" && d.status === "accepted") {
          buttons.push({ key: "end", label: "End deal", variant: "danger", onClick: () => setPending({ action: "end", title: "End this deal?", body: "The offer link stops issuing new codes. Codes already issued can still be redeemed.", danger: true }) });
        }

        return (
          <>
            <Link to="/app/deals" className="mb-3 inline-block text-sm font-semibold text-forest hover:underline">
              ← Deals
            </Link>
            <PageHeader
              eyebrow={
                <span className="flex flex-wrap items-center gap-2">
                  <TeamLink to={`/admin/businesses/${d.campaign.business_id}`}>{d.campaign.business_name}</TeamLink> ×{" "}
                  <TeamLink to={`/admin/verification/${d.influencer.id}`}>@{d.influencer.handle}</TeamLink>
                  {d.campaign.is_managed && <Badge tone="dark">Managed by NextBanyan</Badge>}
                </span>
              }
              title={d.campaign.title}
              description={d.campaign.offer_text}
              action={
                <>
                  <StatusBadge status={d.status} label={DEAL_STATUS_TEXT[d.status]} />
                  {role === "admin" && (
                    <OpenCreatorButton profileId={d.influencer.id} then={`/app/deals/${d.id}`}>
                      {d.awaiting === "influencer" ? "Answer" : "Open"} as @{d.influencer.handle}
                    </OpenCreatorButton>
                  )}
                </>
              }
            />
            {myTurn && (
              <div className="mb-5">
                <Alert tone="info" title="Waiting for your reply">
                  {side === "influencer"
                    ? "Accept, suggest different terms, or decline."
                    : `@${d.influencer.handle} suggested different terms. Accept them or withdraw.`}
                </Alert>
              </div>
            )}
            {!myTurn && d.awaiting && (
              <div className="mb-5">
                <Alert tone="info">
                  Waiting for {d.awaiting === "influencer" ? `@${d.influencer.handle}` : d.campaign.business_name} to reply.
                </Alert>
              </div>
            )}
            <div className="grid gap-5 lg:grid-cols-[1.3fr_1fr]">
              <div className="flex flex-col gap-5">
                <OfferLink deal={d} isInfluencer={side === "influencer"} />
                <Card>
                  <CardHeader title="Terms" />
                  <dl className="grid grid-cols-2 gap-4">
                    <div>
                      <dt className="text-sm text-muted">Commission</dt>
                      <dd className="text-2xl font-extrabold">{formatBps(d.commission_bps)}</dd>
                      <dd className="text-xs text-muted">₹600 bill → {formatINR(Math.floor((60000 * d.commission_bps + 5000) / 10000))}</dd>
                    </div>
                    <div>
                      <dt className="text-sm text-muted">Budget</dt>
                      <dd className="text-2xl font-extrabold">{d.budget_paise != null ? formatINR(d.budget_paise) : "Campaign budget"}</dd>
                    </div>
                    <div>
                      <dt className="text-sm text-muted">Runs</dt>
                      <dd className="font-semibold">
                        {formatDate(d.campaign.starts_at)} – {formatDate(d.campaign.ends_at)}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-sm text-muted">Where</dt>
                      <dd className="font-semibold">{d.campaign.branch_areas.join(", ") || "—"}</dd>
                    </div>
                    <div className="col-span-2">
                      <dt className="text-sm text-muted">Influencer</dt>
                      <dd className="font-semibold">
                        {d.influencer.display_name} · @{d.influencer.handle} · {formatNumber(d.influencer.follower_count)} followers
                      </dd>
                    </div>
                    {d.campaign.terms && (
                      <div className="col-span-2">
                        <dt className="text-sm text-muted">Offer terms</dt>
                        <dd className="whitespace-pre-line text-sm">{d.campaign.terms}</dd>
                      </div>
                    )}
                  </dl>
                  {buttons.length > 0 && (
                    <div className="mt-6 flex flex-wrap gap-2">
                      {buttons.map((b) => (
                        <Button key={b.key} variant={b.variant} onClick={b.onClick}>
                          {b.label}
                        </Button>
                      ))}
                    </div>
                  )}
                  {side === "business" && (
                    <p className="mt-4 text-xs text-muted">
                      {role === "admin" ? "The business pays" : "You pay"} the influencer directly. NextBanyan tracks what's owed from verified bills.
                    </p>
                  )}
                </Card>
              </div>
              <Card>
                <CardHeader title="History" />
                <DealTimeline events={d.events} />
              </Card>
            </div>
            {pending && (
              <ConfirmDialog
                open
                title={pending.title}
                confirmLabel={CONFIRM_LABEL[pending.action]}
                danger={pending.danger}
                loading={action.isPending}
                onCancel={() => {
                  setPending(null);
                  setNote("");
                }}
                onConfirm={() => run(pending)}
              >
                <p>{pending.body}</p>
                <div className="mt-3 text-ink">
                  <TextAreaField label="Note" optional value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} />
                </div>
              </ConfirmDialog>
            )}
            {countering && (
              <CounterDialog
                deal={d}
                onClose={() => setCountering(false)}
                onDone={() => {
                  setCountering(false);
                  toast.success("Counter-offer sent.");
                }}
              />
            )}
          </>
        );
      }}
    </QueryState>
  );
}
