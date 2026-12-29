import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocation } from "react-router";

import { api } from "@/lib/api";
import type { AgeBracket, Campaign, CampaignListItem, CampaignStatus, Deal, MatchResult, Niche, Page } from "@/lib/types";

export type CampaignInput = {
  business_id?: string;
  title: string;
  offer_text: string;
  terms: string | null;
  target_city_id: string;
  target_locality_ids: string[];
  target_age_brackets: AgeBracket[];
  niches: Niche[];
  default_commission_bps: number;
  budget_paise: number;
  min_bill_paise: number | null;
  max_redemptions: number | null;
  code_expiry_hours: number;
  require_phone: boolean;
  refund_window_days: number;
  starts_at: string;
  ends_at: string;
  branch_ids: string[];
};

export type CampaignAction = "launch" | "pause" | "resume" | "complete" | "cancel";

/** Campaign pages live under /app/campaigns for owners and /admin/campaigns for the NextBanyan team. */
export function useCampaignBase(): string {
  const { pathname } = useLocation();
  return pathname.startsWith("/admin") ? "/admin/campaigns" : "/app/campaigns";
}

export function useCampaigns(
  params: { status?: CampaignStatus | ""; q?: string; managed?: boolean; businessId?: string; page: number; pageSize?: number },
  enabled = true,
) {
  return useQuery({
    queryKey: ["campaigns", "list", params],
    queryFn: () =>
      api<Page<CampaignListItem>>("/campaigns", {
        query: {
          status: params.status || undefined,
          q: params.q || undefined,
          managed: params.managed,
          business_id: params.businessId,
          page: params.page,
          page_size: params.pageSize,
        },
      }),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useCampaign(id: string) {
  return useQuery({ queryKey: ["campaigns", id], queryFn: () => api<Campaign>(`/campaigns/${id}`) });
}

export function useCampaignDeals(id: string) {
  return useQuery({ queryKey: ["campaigns", id, "deals"], queryFn: () => api<Deal[]>(`/campaigns/${id}/deals`) });
}

export type MatchFilters = { niche?: Niche | ""; min_followers?: number | null; has_past_campaigns?: "" | "true" | "false" };

export function useMatches(id: string, filters: MatchFilters) {
  return useQuery({
    queryKey: ["campaigns", id, "matches", filters],
    queryFn: () =>
      api<MatchResult[]>(`/campaigns/${id}/matches`, {
        query: {
          niche: filters.niche || undefined,
          min_followers: filters.min_followers ?? undefined,
          has_past_campaigns: filters.has_past_campaigns || undefined,
        },
      }),
    placeholderData: keepPreviousData,
  });
}

export function useCreateCampaign() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ body, launch }: { body: CampaignInput; launch: boolean }) =>
      api<Campaign>("/campaigns", { method: "POST", body: { ...body, launch } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["campaigns"] }),
  });
}

export function useUpdateCampaign(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Partial<CampaignInput>) => api<Campaign>(`/campaigns/${id}`, { method: "PATCH", body }),
    onSuccess: (data) => {
      qc.setQueryData(["campaigns", id], data);
      void qc.invalidateQueries({ queryKey: ["campaigns"] });
    },
  });
}

export function useCampaignAction(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (action: CampaignAction) => api<Campaign>(`/campaigns/${id}/status`, { method: "POST", body: { action } }),
    onSuccess: (data) => {
      qc.setQueryData(["campaigns", id], data);
      void qc.invalidateQueries({ queryKey: ["campaigns"] });
      void qc.invalidateQueries({ queryKey: ["deals"] });
    },
  });
}

export const BLOCK_REASONS: Record<string, string> = {
  business_suspended: "The business is suspended, so no codes can be issued.",
  not_launched: "This campaign is a draft. Launch it to start issuing codes.",
  not_started: "This campaign hasn't started yet.",
  paused: "Paused: offer pages show “This offer has ended” until you resume.",
  ended: "This campaign has ended. No new codes are issued.",
  budget_reached: "The commission budget has been used up, so code issuing is paused.",
  max_redemptions: "The redemption limit has been reached, so code issuing is paused.",
};
