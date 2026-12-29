import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocation } from "react-router";

import { api } from "@/lib/api";
import type {
  AccountType,
  AgeBracket,
  BonusMetric,
  BookingDetail,
  BookingStatus,
  ContentRating,
  InviteResult,
  Language,
  LaunchCampaign,
  LaunchCampaignListItem,
  LaunchEarnings,
  LaunchIndustry,
  LaunchMatch,
  LaunchObjective,
  LaunchPayout,
  LaunchQueue,
  LaunchReport,
  LaunchStatus,
  LaunchTemplates,
  LedgerEntry,
  LedgerKind,
  Booking,
  Page,
  PageGroup,
  PayoutKind,
  Recommendation,
} from "@/lib/types";

/** Launch pages live under /app/launch for brands and /admin/launch for the NextBanyan team. */
export function useLaunchBase(): string {
  const { pathname } = useLocation();
  return pathname.startsWith("/admin") ? "/admin/launch" : "/app/launch";
}

export type WaveInput = { name: string; brief?: string | null; publish_from: string; publish_until: string };
export type LineInput = { wave: number; account_type: AccountType; pages_needed: number; base_paise: number; bonus_paise: number };
export type LaunchInput = {
  business_id?: string;
  title: string;
  industry: LaunchIndustry;
  objective: LaunchObjective;
  brief: string;
  deliverables: string;
  dos_and_donts: string | null;
  destination_url: string | null;
  target_city_ids: string[];
  target_states: string[];
  target_age_brackets: AgeBracket[];
  languages: Language[];
  max_content_rating: ContentRating;
  launch_date: string | null;
  budget_paise: number;
  bonus_metric: BonusMetric;
  bonus_threshold: number | null;
  bonus_window_hours: number;
  result_label: string | null;
  waves: WaveInput[];
  lines: LineInput[];
};

const invalidateLaunch = (qc: ReturnType<typeof useQueryClient>) => {
  void qc.invalidateQueries({ queryKey: ["launch"] });
  void qc.invalidateQueries({ queryKey: ["invoices"] }); // campaign payments settle its invoices
  void qc.invalidateQueries({ queryKey: ["notifications"] });
};

export function useLaunchTemplates() {
  return useQuery({
    queryKey: ["launch", "templates"],
    queryFn: () => api<LaunchTemplates>("/launch/templates"),
    staleTime: 10 * 60_000,
  });
}

export function useRecommend() {
  return useMutation({
    mutationFn: (body: {
      budget_paise: number;
      industry: LaunchIndustry;
      wave_weights: number[];
      languages: Language[];
      max_content_rating: ContentRating;
      include_bonus: boolean;
      include_designers: boolean;
    }) => api<Recommendation>("/launch/recommend", { method: "POST", body }),
  });
}

export function useLaunchCampaigns(
  params: { status?: LaunchStatus | ""; q?: string; businessId?: string; page: number; pageSize?: number },
  enabled = true,
) {
  return useQuery({
    queryKey: ["launch", "list", params],
    queryFn: () =>
      api<Page<LaunchCampaignListItem>>("/launch/campaigns", {
        query: { status: params.status, q: params.q, business_id: params.businessId, page: params.page, page_size: params.pageSize },
      }),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useLaunchCampaign(id: string, enabled = true) {
  return useQuery({
    queryKey: ["launch", "campaign", id],
    queryFn: () => api<LaunchCampaign>(`/launch/campaigns/${id}`),
    enabled: enabled && !!id,
  });
}

export function useSaveLaunch(id?: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: LaunchInput) =>
      id
        ? api<LaunchCampaign>(`/launch/campaigns/${id}`, { method: "PUT", body })
        : api<LaunchCampaign>("/launch/campaigns", { method: "POST", body }),
    onSuccess: (c) => {
      qc.setQueryData(["launch", "campaign", c.id], c);
      invalidateLaunch(qc);
    },
  });
}

export function useUpdateLaunch(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Partial<Pick<LaunchInput, "title" | "brief" | "deliverables" | "dos_and_donts" | "destination_url" | "budget_paise">>) =>
      api<LaunchCampaign>(`/launch/campaigns/${id}`, { method: "PATCH", body }),
    onSuccess: (c) => {
      qc.setQueryData(["launch", "campaign", c.id], c);
      invalidateLaunch(qc);
    },
  });
}

export function useLaunchAction(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (action: "launch" | "complete" | "cancel") =>
      api<LaunchCampaign>(`/launch/campaigns/${id}/${action}`, {
        method: "POST",
        body: action === "launch" ? { accept_declarations: true } : undefined,
      }),
    onSuccess: (c) => {
      qc.setQueryData(["launch", "campaign", c.id], c);
      invalidateLaunch(qc);
    },
  });
}

export function useAddLine(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { wave_id: string; account_type: AccountType; pages_needed: number; base_paise: number; bonus_paise: number }) =>
      api<LaunchCampaign>(`/launch/campaigns/${id}/lines`, { method: "POST", body }),
    onSuccess: (c) => {
      qc.setQueryData(["launch", "campaign", c.id], c);
      invalidateLaunch(qc);
    },
  });
}

export function useUpdateLine(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ lineId, pages_needed }: { lineId: string; pages_needed: number }) =>
      api<LaunchCampaign>(`/launch/campaigns/${id}/lines/${lineId}`, { method: "PATCH", body: { pages_needed } }),
    onSuccess: (c) => {
      qc.setQueryData(["launch", "campaign", c.id], c);
      invalidateLaunch(qc);
    },
  });
}

export function useLineMatches(campaignId: string, lineId: string | null) {
  return useQuery({
    queryKey: ["launch", "matches", campaignId, lineId],
    queryFn: () => api<LaunchMatch[]>(`/launch/campaigns/${campaignId}/lines/${lineId}/matches`),
    enabled: !!lineId,
  });
}

export function useInvite(campaignId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ lineId, influencer_ids, group_id }: { lineId: string; influencer_ids?: string[]; group_id?: string }) =>
      api<InviteResult>(`/launch/campaigns/${campaignId}/lines/${lineId}/invites`, {
        method: "POST",
        body: { influencer_ids: influencer_ids ?? [], group_id },
      }),
    onSuccess: () => invalidateLaunch(qc),
  });
}

export function useFillLine(campaignId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (lineId: string) => api<InviteResult>(`/launch/campaigns/${campaignId}/lines/${lineId}/fill`, { method: "POST" }),
    onSuccess: () => invalidateLaunch(qc),
  });
}

export function useCampaignBookings(campaignId: string) {
  return useQuery({
    queryKey: ["launch", "campaign", campaignId, "bookings"],
    queryFn: () => api<Booking[]>(`/launch/campaigns/${campaignId}/bookings`),
  });
}

export function useLaunchReport(campaignId: string, enabled = true) {
  return useQuery({
    queryKey: ["launch", "campaign", campaignId, "report"],
    queryFn: () => api<LaunchReport>(`/launch/campaigns/${campaignId}/report`),
    enabled,
  });
}

export function useLedger(campaignId: string) {
  return useQuery({
    queryKey: ["launch", "campaign", campaignId, "ledger"],
    queryFn: () => api<LedgerEntry[]>(`/launch/campaigns/${campaignId}/ledger`),
  });
}

export function useRecordLedger(campaignId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { kind: LedgerKind; amount_paise: number; reference: string; note?: string | null }) =>
      api<LedgerEntry>(`/launch/campaigns/${campaignId}/ledger`, { method: "POST", body }),
    onSuccess: () => invalidateLaunch(qc),
  });
}

export function usePageGroups(businessId?: string, enabled = true) {
  return useQuery({
    queryKey: ["launch", "groups", businessId ?? "mine"],
    queryFn: () => api<PageGroup[]>("/launch/groups", { query: { business_id: businessId } }),
    enabled,
  });
}

export function useCreateGroup() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { name: string; influencer_ids: string[]; business_id?: string }) =>
      api<PageGroup>("/launch/groups", { method: "POST", body }),
    onSuccess: () => invalidateLaunch(qc),
  });
}

export function useDeleteGroup() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<void>(`/launch/groups/${id}`, { method: "DELETE" }),
    onSuccess: () => invalidateLaunch(qc),
  });
}

// ---- bookings --------------------------------------------------------------------------------

export type BookingView = "offers" | "active" | "done";

/** A page's own offers and bookings; for admins everybody's, with the other filters. */
export function useBookings(params: {
  view?: BookingView | "";
  page: number;
  q?: string;
  business_id?: string;
  influencer_id?: string;
}) {
  return useQuery({
    queryKey: ["launch", "bookings", params],
    queryFn: () => api<Page<Booking>>("/launch/bookings", { query: params }),
    placeholderData: keepPreviousData,
  });
}

export function useBooking(id: string) {
  return useQuery({ queryKey: ["launch", "booking", id], queryFn: () => api<BookingDetail>(`/launch/bookings/${id}`) });
}

type BookingAction =
  | { action: "accept" }
  | { action: "decline"; reason?: string | null }
  | { action: "withdraw" }
  | { action: "review"; decision: "approve" | "changes"; feedback?: string | null }
  | { action: "publish"; post_url: string }
  | { action: "verify" }
  | { action: "conversions"; conversions: number }
  | { action: "bonus"; earned: boolean; note?: string | null }
  | { action: "cancel"; reason: string }
  | { action: "dispute"; reason: string }
  | { action: "dispute/resolve"; resolution: string; cancel_booking: boolean }
  | { action: "metrics/confirm"; views?: number | null; reach?: number | null; shares?: number | null; likes?: number | null };

export function useBookingAction(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ action, ...body }: BookingAction) =>
      api<BookingDetail>(`/launch/bookings/${id}/${action}`, {
        method: "POST",
        body: Object.keys(body).length ? body : undefined,
      }),
    onSuccess: (data) => {
      qc.setQueryData(["launch", "booking", id], data);
      invalidateLaunch(qc);
    },
  });
}

export type DraftInput = {
  caption: string;
  files: File[];
  mediaLink?: string;
  /** Send a designer's approved design instead of files. */
  designId?: string | null;
  /** Designers: the work is theirs and may be posted. */
  confirmRights?: boolean;
};

export function useSubmitDraft(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ caption, mediaLink, files, designId, confirmRights }: DraftInput) => {
      const form = new FormData();
      form.append("caption", caption);
      if (mediaLink?.trim()) form.append("media_link", mediaLink.trim());
      if (designId) form.append("design_id", designId);
      if (confirmRights) form.append("confirm_rights", "true");
      files.forEach((f) => form.append("files", f));
      return api<BookingDetail>(`/launch/bookings/${id}/submissions`, { method: "POST", body: form });
    },
    onSuccess: (data) => {
      qc.setQueryData(["launch", "booking", id], data);
      invalidateLaunch(qc);
    },
  });
}

export function useSubmitMetrics(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ file, ...numbers }: { file: File; views?: string; reach?: string; shares?: string; likes?: string }) => {
      const form = new FormData();
      form.append("file", file);
      for (const [k, v] of Object.entries(numbers)) if (v && v.trim()) form.append(k, v.replace(/[,\s]/g, ""));
      return api<BookingDetail>(`/launch/bookings/${id}/metrics`, { method: "POST", body: form });
    },
    onSuccess: (data) => {
      qc.setQueryData(["launch", "booking", id], data);
      invalidateLaunch(qc);
    },
  });
}

export function useRecordLaunchPayout(bookingId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { kind: PayoutKind; amount_paise: number; reference: string; note?: string | null }) =>
      api<LaunchPayout>(`/launch/bookings/${bookingId}/payouts`, { method: "POST", body }),
    onSuccess: () => invalidateLaunch(qc),
  });
}

export function useConfirmLaunchPayout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payoutId: string) => api<LaunchPayout>(`/launch/payouts/${payoutId}/confirm`, { method: "POST" }),
    onSuccess: () => invalidateLaunch(qc),
  });
}

export function useLaunchEarnings(enabled = true) {
  return useQuery({ queryKey: ["launch", "earnings"], queryFn: () => api<LaunchEarnings>("/launch/earnings"), enabled });
}

export function useLaunchQueue() {
  return useQuery({ queryKey: ["launch", "queue"], queryFn: () => api<LaunchQueue>("/admin/launch/queue") });
}

export const submissionMediaUrl = (submissionId: string, index: number) =>
  `/api/v1/launch/submissions/${submissionId}/media/${index}`;
export const bookingInsightsUrl = (bookingId: string) => `/api/v1/launch/bookings/${bookingId}/insights`;

// ---- labels ----------------------------------------------------------------------------------

export const LAUNCH_STATUS_TEXT: Record<LaunchStatus, string> = {
  draft: "Draft",
  active: "Running",
  completed: "Completed",
  cancelled: "Cancelled",
};

/** What a booking status means to the brand, and below to the page (use `bookingStatus`). */
export const BOOKING_STATUS_TEXT: Record<BookingStatus, string> = {
  offered: "Offer sent",
  declined: "Declined",
  expired: "Offer expired",
  withdrawn: "Withdrawn",
  accepted: "Accepted",
  submitted: "Draft to review",
  changes_requested: "Changes requested",
  approved: "Approved, waiting to post",
  published: "Posted, being checked",
  verified: "Verified",
  completed: "Done",
  cancelled: "Cancelled",
};

const PAGE_STATUS_TEXT: Record<BookingStatus, string> = {
  offered: "New offer",
  declined: "You declined",
  expired: "Expired",
  withdrawn: "Withdrawn",
  accepted: "Send your draft",
  submitted: "Draft sent",
  changes_requested: "Changes requested",
  approved: "Ready to post",
  published: "Posted, being checked",
  verified: "Verified",
  completed: "Done",
  cancelled: "Cancelled",
};

const DESIGN_STATUS_TEXT: Partial<Record<BookingStatus, string>> = { submitted: "Design to review", verified: "Approved", completed: "Approved" };
const DESIGNER_STATUS_TEXT: Partial<Record<BookingStatus, string>> = {
  accepted: "Send your design",
  submitted: "Design sent",
  verified: "Approved",
  completed: "Approved",
};

/** A booking's status in words, for the brand or for the page or designer. */
export function bookingStatus(b: { status: BookingStatus; is_design: boolean }, viewer: "brand" | "page"): string {
  if (viewer === "page") return (b.is_design && DESIGNER_STATUS_TEXT[b.status]) || PAGE_STATUS_TEXT[b.status];
  return (b.is_design && DESIGN_STATUS_TEXT[b.status]) || BOOKING_STATUS_TEXT[b.status];
}

export const BOOKING_TONE: Partial<Record<BookingStatus, string>> = {
  offered: "proposed",
  accepted: "accepted",
  submitted: "pending",
  changes_requested: "pending",
  approved: "accepted",
  published: "pending",
  verified: "verified",
  completed: "completed",
  declined: "declined",
  expired: "expired",
  withdrawn: "withdrawn",
  cancelled: "cancelled",
};

export const INDUSTRY_LABEL: Record<LaunchIndustry, string> = {
  movie: "Movie",
  automobile: "Car launch",
  cosmetics: "Cosmetics",
  restaurant: "Restaurant",
  fashion: "Fashion",
  event: "Event",
  app: "Mobile app",
  other: "Other",
};

export const OBJECTIVES: { value: LaunchObjective; label: string }[] = [
  { value: "awareness", label: "Awareness" },
  { value: "traffic", label: "Clicks to a link (e.g. bookings)" },
  { value: "conversions", label: "Confirmed sales, test drives or installs" },
];

export const BONUS_METRICS: { value: BonusMetric; label: string }[] = [
  { value: "link_clicks", label: "Valid link clicks (counted by NextBanyan)" },
  { value: "conversions", label: "Results you confirm (purchases, test drives…)" },
  { value: "none", label: "No bonus: fixed fee only" },
];

export const FLAG_TEXT: Record<string, string> = {
  single_source: "One network sent most clicks",
  bot_heavy: "Lots of bot traffic",
  click_burst: "Clicks came in a sudden burst",
  late_post: "Posted after the window closed",
  metrics_outlier: "Reach looks too high for the page",
};
