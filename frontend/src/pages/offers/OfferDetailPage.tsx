import clsx from "clsx";
import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router";

import {
  Alert,
  Button,
  Card,
  CardHeader,
  CheckboxField,
  ConfirmDialog,
  CopyButton,
  PageHeader,
  QueryState,
  StatusBadge,
  TextAreaField,
  TextField,
  useToast,
} from "@/components/ui";
import {
  BOOKING_TONE,
  bookingStatus,
  submissionMediaUrl,
  useBooking,
  useBookingAction,
  useConfirmLaunchPayout,
  useSubmitDraft,
  useSubmitMetrics,
} from "@/features/launch/api";
import { useMyProfile } from "@/features/influencer/api";
import { DraftView, MetricsLine, PaymentsList, Timeline } from "@/features/launch/BookingParts";
import { OfferPreview } from "@/features/launch/OfferPreview";
import { errorMessage } from "@/lib/api";
import { formatDateTime, formatINR, formatNumber } from "@/lib/format";
import type { BookingDetail, LaunchPayout } from "@/lib/types";

/** Same rule as the API: an ad label (#ad, Sponsored, Paid partnership…) in the first 125 characters. */
const DISCLOSURE = /(?<![\w#])#?(ad|ads|advertisement|sponsored|collaboration|collab|partnership|paidpartnership)(?!\w)/i;
const DISCLOSURE_WINDOW = 125;
const MAX_IMAGES = 4;
const MAX_IMAGE_BYTES = 5 * 1024 * 1024;

function disclosureState(caption: string): "ok" | "late" | "missing" {
  const m = DISCLOSURE.exec(caption);
  if (!m) return "missing";
  return m.index < DISCLOSURE_WINDOW ? "ok" : "late";
}

const tooBig = (files: File[]) => files.some((f) => f.size > MAX_IMAGE_BYTES);

function ImagesField({ label, files, onChange }: { label: string; files: File[]; onChange: (files: File[]) => void }) {
  const previews = useMemo(() => files.map((f) => URL.createObjectURL(f)), [files]);
  useEffect(() => () => previews.forEach((u) => URL.revokeObjectURL(u)), [previews]);
  return (
    <div>
      <label htmlFor="draft-files" className="text-sm font-semibold">
        {label} (up to {MAX_IMAGES} images, 5 MB each)
      </label>
      <input
        id="draft-files"
        type="file"
        accept="image/jpeg,image/png,image/webp"
        multiple
        className="mt-1.5 block w-full text-sm file:mr-3 file:rounded-full file:border-0 file:bg-ink file:px-4 file:py-2 file:font-semibold file:text-cream"
        onChange={(e) => onChange(Array.from(e.target.files ?? []).slice(0, MAX_IMAGES))}
      />
      {tooBig(files) && <p className="mt-1 text-sm font-medium text-danger">Each image must be 5 MB or less.</p>}
      {previews.length > 0 && (
        <div className="mt-3 grid grid-cols-4 gap-2">
          {previews.map((u, i) => (
            <img key={u} src={u} alt={`Selected image ${i + 1}`} className="aspect-square w-full rounded-xl object-cover" />
          ))}
        </div>
      )}
    </div>
  );
}

/** A designer's finished design: images, an optional suggested caption and their word it's theirs. */
function DesignForm({ booking }: { booking: BookingDetail }) {
  const submit = useSubmitDraft(booking.id);
  const toast = useToast();
  const last = booking.submissions[booking.submissions.length - 1];
  const [caption, setCaption] = useState(last?.caption ?? "");
  const [files, setFiles] = useState<File[]>([]);
  const [rights, setRights] = useState(false);
  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        submit.mutate(
          { caption, files, confirmRights: rights },
          { onSuccess: () => toast.success("Design sent. You'll hear back as soon as it's reviewed."), onError: (err) => toast.error(errorMessage(err)) },
        );
      }}
    >
      <ImagesField label="Your design" files={files} onChange={setFiles} />
      <TextAreaField
        label="Caption idea"
        optional
        rows={3}
        maxLength={2200}
        value={caption}
        onChange={(e) => setCaption(e.target.value)}
        hint="Pages write their own captions, but a good line helps."
      />
      <CheckboxField
        label="This is my own work, and the brand and the pages in this campaign may post it."
        hint="Don't use photos, film stills, music or logos you don't have permission for."
        checked={rights}
        onChange={(e) => setRights(e.target.checked)}
      />
      <Button type="submit" loading={submit.isPending} disabled={!files.length || tooBig(files) || !rights} className="self-start">
        Send for approval
      </Button>
    </form>
  );
}

/** Approved designs from the campaign's designers; picking one sends it as the page's draft. */
function DesignPicker({ booking, value, onChange }: { booking: BookingDetail; value: string | null; onChange: (id: string | null) => void }) {
  return (
    <fieldset>
      <legend className="text-sm font-semibold">Use a design made for this campaign</legend>
      <p className="text-sm text-muted">The brand has already approved these. Or make your own below.</p>
      <ul className="mt-2 grid grid-cols-2 gap-3 sm:grid-cols-3">
        {booking.designs.map((d) => {
          const picked = value === d.submission_id;
          return (
            <li key={d.submission_id} className={clsx("overflow-hidden rounded-2xl border bg-paper", picked ? "border-ink ring-2 ring-lime" : "border-line")}>
              <a href={submissionMediaUrl(d.submission_id, 0)} target="_blank" rel="noreferrer" className="block">
                <img src={submissionMediaUrl(d.submission_id, 0)} alt={`Design by @${d.designer_handle}`} className="aspect-square w-full object-cover" />
              </a>
              <div className="flex flex-col gap-2 p-2">
                <p className="truncate text-xs text-muted">
                  @{d.designer_handle}
                  {d.media_count > 1 && ` · ${d.media_count} images`}
                </p>
                <Button size="sm" variant={picked ? "primary" : "secondary"} aria-pressed={picked} onClick={() => onChange(picked ? null : d.submission_id)}>
                  {picked ? "Using this" : "Use this"}
                </Button>
              </div>
            </li>
          );
        })}
      </ul>
    </fieldset>
  );
}

function DraftForm({ booking }: { booking: BookingDetail }) {
  const submit = useSubmitDraft(booking.id);
  const toast = useToast();
  const last = booking.submissions[booking.submissions.length - 1];
  const [caption, setCaption] = useState(last?.caption ?? "#ad ");
  const [link, setLink] = useState(last?.media_link ?? "");
  const [files, setFiles] = useState<File[]>([]);
  const [designId, setDesignId] = useState<string | null>(null);
  const state = disclosureState(caption);

  function pickDesign(id: string | null) {
    setDesignId(id);
    const idea = booking.designs.find((d) => d.submission_id === id)?.caption;
    if (idea && caption.trim() === "#ad") setCaption(`#ad ${idea}`);
  }

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        submit.mutate(
          designId ? { caption, files: [], designId } : { caption, mediaLink: link, files },
          { onSuccess: () => toast.success("Draft sent. You'll hear back as soon as it's reviewed."), onError: (err) => toast.error(errorMessage(err)) },
        );
      }}
    >
      {booking.designs.length > 0 && <DesignPicker booking={booking} value={designId} onChange={pickDesign} />}
      {!designId && (
        <>
          <ImagesField label="Your meme or post" files={files} onChange={setFiles} />
          <TextField
            label="Or a link to your draft"
            optional
            type="url"
            placeholder="https://drive.google.com/… (for a video)"
            value={link}
            onChange={(e) => setLink(e.target.value)}
          />
        </>
      )}
      <TextAreaField
        label="Caption you'll post"
        rows={5}
        maxLength={2200}
        value={caption}
        onChange={(e) => setCaption(e.target.value)}
        hint={`${caption.length}/2,200`}
      />
      {state === "ok" && <Alert tone="success">Labelled as an ad near the start. Good to go.</Alert>}
      {state === "late" && <Alert tone="warn">Move the ad label to the start, so people see it before “… more”.</Alert>}
      {state === "missing" && (
        <Alert tone="warn">Add an ad label at the start: #ad, Sponsored or Paid partnership. India's ASCI rules require it, and NextBanyan checks it.</Alert>
      )}
      <Button
        type="submit"
        loading={submit.isPending}
        disabled={state !== "ok" || (!designId && (tooBig(files) || (!files.length && !link.trim())))}
        className="self-start"
      >
        Send for approval
      </Button>
    </form>
  );
}

function PublishForm({ booking }: { booking: BookingDetail }) {
  const action = useBookingAction(booking.id);
  const toast = useToast();
  const [url, setUrl] = useState("");
  const now = Date.now();
  const opens = new Date(booking.wave.publish_from).getTime();
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        action.mutate({ action: "publish", post_url: url.trim() }, { onSuccess: () => toast.success("Thanks! NextBanyan checks the post next."), onError: (err) => toast.error(errorMessage(err)) });
      }}
    >
      {now < opens - 3_600_000 && (
        <Alert tone="info">Your window opens {formatDateTime(booking.wave.publish_from)}. Please don't post earlier: the brand is timing the launch.</Alert>
      )}
      <TextField
        label="Link to your live post"
        type="url"
        placeholder="https://www.instagram.com/p/…"
        hint="Paste the link after you post. Put your tracking link in the Story's link sticker or your bio."
        value={url}
        onChange={(e) => setUrl(e.target.value)}
      />
      <Button type="submit" loading={action.isPending} disabled={!url.trim()} className="self-start">
        I've posted it
      </Button>
    </form>
  );
}

function InsightsForm({ booking }: { booking: BookingDetail }) {
  const submit = useSubmitMetrics(booking.id);
  const toast = useToast();
  const [values, setValues] = useState({ views: "", reach: "", shares: "", likes: "" });
  const [file, setFile] = useState<File | null>(null);
  const instagram = useMyProfile().data?.instagram;
  const automatic = !!instagram?.username && !instagram.needs_login;
  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (!file) return;
        submit.mutate({ file, ...values }, { onSuccess: () => toast.success("Insights sent."), onError: (err) => toast.error(errorMessage(err)) });
      }}
    >
      <p className="text-sm text-muted">
        {automatic
          ? "You connected Instagram, so a post's or reel's numbers arrive by themselves within about two days. Only send them if they don't, or for a story."
          : "A day after posting, send the numbers from Instagram insights with a screenshot. Brands see them; NextBanyan checks them."}
      </p>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {(["views", "reach", "shares", "likes"] as const).map((k) => (
          <TextField key={k} label={k[0].toUpperCase() + k.slice(1)} inputMode="numeric" value={values[k]} onChange={(e) => setValues({ ...values, [k]: e.target.value })} />
        ))}
      </div>
      <div>
        <label htmlFor="insights-file" className="text-sm font-semibold">
          Insights screenshot
        </label>
        <input
          id="insights-file"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="mt-1.5 block w-full text-sm file:mr-3 file:rounded-full file:border-0 file:bg-ink file:px-4 file:py-2 file:font-semibold file:text-cream"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
      </div>
      <Button type="submit" variant="secondary" loading={submit.isPending} disabled={!file} className="self-start">
        Send insights
      </Button>
    </form>
  );
}

function DisputeBox({ booking }: { booking: BookingDetail }) {
  const action = useBookingAction(booking.id);
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  if (booking.dispute && !booking.dispute.resolved_at) {
    return <Alert tone="warn" title="Problem reported">The NextBanyan team is looking into it.</Alert>;
  }
  if (booking.dispute?.resolved_at) {
    return <Alert tone="info" title="Problem resolved">{booking.dispute.resolution}</Alert>;
  }
  return open ? (
    <form
      className="flex flex-col gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        action.mutate({ action: "dispute", reason: reason.trim() }, { onSuccess: () => toast.success("The NextBanyan team has been told."), onError: (err) => toast.error(errorMessage(err)) });
      }}
    >
      <TextAreaField label="What's the problem?" value={reason} onChange={(e) => setReason(e.target.value)} />
      <div className="flex gap-2">
        <Button type="submit" variant="danger" disabled={!reason.trim()} loading={action.isPending}>
          Report it
        </Button>
        <Button variant="ghost" onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
    </form>
  ) : (
    <Button variant="ghost" size="sm" onClick={() => setOpen(true)}>
      Report a problem
    </Button>
  );
}

export default function OfferDetailPage() {
  const { id = "" } = useParams();
  const booking = useBooking(id);
  const action = useBookingAction(id);
  const confirmPay = useConfirmLaunchPayout();
  const toast = useToast();
  const [declining, setDeclining] = useState(false);
  const [declineReason, setDeclineReason] = useState("");
  const [confirming, setConfirming] = useState<LaunchPayout | null>(null);

  return (
    <QueryState query={booking}>
      {(b) => {
        const offer = (
          <OfferPreview
            offer={{
              title: b.campaign.title,
              businessName: b.campaign.business_name,
              waveName: b.wave.name,
              publishFrom: b.wave.publish_from,
              publishUntil: b.wave.publish_until,
              basePaise: b.base_paise,
              bonusPaise: b.bonus_paise,
              brief: b.campaign.brief + (b.wave.brief ? `\n${b.wave.brief}` : ""),
              deliverables: b.campaign.deliverables,
              bonusCondition: b.campaign.bonus_condition,
              paymentTerms: b.payment_terms,
              guidelines: b.campaign.guidelines,
              dosAndDonts: b.campaign.dos_and_donts,
              designDueAt: b.design_due_at,
            }}
          />
        );
        const latest = b.submissions[b.submissions.length - 1];
        const live = ["published", "verified", "completed"].includes(b.status);
        return (
          <>
            <Link to="/app/offers" className="mb-3 inline-block text-sm font-semibold text-forest hover:underline">
              ← Brand offers
            </Link>
            <PageHeader
              eyebrow={b.campaign.business_name}
              title={b.campaign.title}
              description={b.wave.name}
              action={<StatusBadge status={BOOKING_TONE[b.status] ?? b.status} label={bookingStatus(b, "page")} />}
            />
            {b.next_step && b.status !== "offered" && (
              <div className="mb-5">
                <Alert tone={b.awaiting === "page" ? "warn" : "info"} title={b.awaiting === "page" ? "Your turn" : "What happens next"}>
                  {b.next_step}
                </Alert>
              </div>
            )}
            {b.cancel_reason && (
              <div className="mb-5">
                <Alert tone="error" title="This booking was cancelled">
                  {b.cancel_reason}
                </Alert>
              </div>
            )}
            <div className="grid gap-5 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
              <div className="flex flex-col gap-5">
                {b.status === "offered" && (
                  <Card className="border-2 border-lime">
                    {offer}
                    <p className="mt-4 text-sm text-muted">Reply by {formatDateTime(b.offer_expires_at)}. After that the offer goes to another {b.is_design ? "designer" : "page"}.</p>
                    <div className="mt-4 flex flex-wrap gap-2">
                      <Button
                        size="lg"
                        loading={action.isPending && action.variables?.action === "accept"}
                        onClick={() => action.mutate({ action: "accept" }, { onSuccess: () => toast.success(`Accepted! Send your ${b.is_design ? "design" : "draft"} next.`), onError: (e) => toast.error(errorMessage(e)) })}
                      >
                        Accept offer
                      </Button>
                      <Button size="lg" variant="secondary" onClick={() => setDeclining(true)}>
                        Decline
                      </Button>
                    </div>
                  </Card>
                )}
                {(b.status === "accepted" || b.status === "changes_requested") && (
                  <Card>
                    <CardHeader
                      title={`Send ${b.status === "changes_requested" ? "a new" : "your"} ${b.is_design ? "design" : "draft"}`}
                      description={
                        b.is_design
                          ? "Make it original and ready to post. Use only the brand's approved material."
                          : "Make it original, use only the brand's approved material, and label it as an ad."
                      }
                    />
                    {b.status === "changes_requested" && latest && (
                      <div className="mb-4">
                        <DraftView submission={latest} compact isDesign={b.is_design} />
                      </div>
                    )}
                    {b.is_design ? <DesignForm booking={b} /> : <DraftForm booking={b} />}
                  </Card>
                )}
                {b.status === "submitted" && latest && (
                  <Card>
                    <CardHeader title={b.is_design ? "Your design" : "Your draft"} description="Waiting for the brand's approval." />
                    <DraftView submission={latest} isDesign={b.is_design} />
                  </Card>
                )}
                {b.is_design && live && latest && (
                  <Card>
                    <CardHeader title="Your design" description="Approved. The campaign's pages can post it now." />
                    <DraftView submission={latest} isDesign />
                  </Card>
                )}
                {(b.status === "approved" || live) && b.tracking_url && (
                  <Card className={b.status === "approved" ? "border-2 border-lime" : undefined}>
                    <CardHeader
                      title="Your tracking link"
                      description={
                        b.campaign.bonus_metric === "link_clicks"
                          ? `Only clicks on this link count toward your bonus (${b.campaign.bonus_condition}).`
                          : "Use it in your Story's link sticker or your bio."
                      }
                    />
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                      <code className="min-w-0 flex-1 break-all rounded-xl bg-cream px-4 py-3 text-sm text-forest">{b.tracking_url}</code>
                      <CopyButton text={b.tracking_url} label="Copy link" variant="primary" size="md" />
                    </div>
                    {live && <p className="mt-3 text-sm">{formatNumber(b.valid_clicks)} valid clicks so far.</p>}
                  </Card>
                )}
                {b.status === "approved" && (
                  <Card>
                    <CardHeader title="Post it" description={`Between ${formatDateTime(b.wave.publish_from)} and ${formatDateTime(b.wave.publish_until)}.`} />
                    {latest && (
                      <div className="mb-4">
                        <DraftView submission={latest} compact />
                      </div>
                    )}
                    <PublishForm booking={b} />
                  </Card>
                )}
                {live && !b.is_design && (
                  <Card>
                    <CardHeader title="Results" />
                    {b.post_url && (
                      <p className="mb-3 text-sm">
                        <a href={b.post_url} target="_blank" rel="noreferrer noopener" className="font-semibold text-forest underline">
                          Your post
                        </a>{" "}
                        · posted {formatDateTime(b.published_at)}
                      </p>
                    )}
                    <MetricsLine booking={b} />
                    {!b.metrics.confirmed_at && (
                      <div className="mt-4">
                        <InsightsForm booking={b} />
                      </div>
                    )}
                    {b.bonus_status && (
                      <p className="mt-4 text-sm">
                        Bonus:{" "}
                        <span className="font-semibold">
                          {{ pending: "results still coming in", earned: `earned ${formatINR(b.bonus_paise)}`, missed: "not reached this time", held: "being checked by NextBanyan" }[b.bonus_status]}
                        </span>
                      </p>
                    )}
                  </Card>
                )}
              </div>
              <div className="flex flex-col gap-5">
                {b.status !== "offered" && <Card>{offer}</Card>}
                {(live || b.payouts.length > 0) && (
                  <Card>
                    <CardHeader title="Payments from NextBanyan" />
                    <PaymentsList payouts={b.payouts} isDesign={b.is_design} onConfirm={setConfirming} confirmingId={confirmPay.isPending ? confirming?.id : null} />
                    {b.payout_due_at && !b.base_paid_paise && <p className="mt-2 text-sm text-muted">{b.is_design ? "Your fee is" : "Base fee"} due by {formatDateTime(b.payout_due_at)}.</p>}
                  </Card>
                )}
                <Card>
                  <CardHeader title="History" />
                  <Timeline entries={b.timeline} />
                </Card>
                {b.status !== "offered" && <DisputeBox booking={b} />}
              </div>
            </div>
            <ConfirmDialog
              open={declining}
              title="Decline this offer?"
              confirmLabel="Decline"
              danger
              loading={action.isPending && action.variables?.action === "decline"}
              onCancel={() => setDeclining(false)}
              onConfirm={() =>
                action.mutate(
                  { action: "decline", reason: declineReason.trim() || null },
                  { onSuccess: () => toast.success("Declined."), onError: (e) => toast.error(errorMessage(e)), onSettled: () => setDeclining(false) },
                )
              }
            >
              <p>The brand is told and the slot goes to another {b.is_design ? "designer" : "page"}. A reason helps them plan next time.</p>
              <div className="mt-3 text-ink">
                <TextAreaField label="Reason" optional value={declineReason} onChange={(e) => setDeclineReason(e.target.value)} />
              </div>
            </ConfirmDialog>
            <ConfirmDialog
              open={confirming != null}
              title="Confirm you received this payment?"
              confirmLabel="Yes, I received it"
              loading={confirmPay.isPending}
              onCancel={() => setConfirming(null)}
              onConfirm={() =>
                confirming &&
                confirmPay.mutate(confirming.id, {
                  onSuccess: () => toast.success("Thanks for confirming."),
                  onError: (e) => toast.error(errorMessage(e)),
                  onSettled: () => setConfirming(null),
                })
              }
            >
              {confirming && `${formatINR(confirming.amount_paise)} (${confirming.kind === "bonus" ? "bonus" : b.is_design ? "design fee" : "base fee"}), reference ${confirming.reference}. Only confirm once it has reached you.`}
            </ConfirmDialog>
          </>
        );
      }}
    </QueryState>
  );
}
