import { useQuery } from "@tanstack/react-query";

import { ApiError, api, buildUrl } from "@/lib/api";
import type { AdminOverview, BusinessReport, InfluencerReport, PublicInfluencer } from "@/lib/types";

export type ReportScope = { businessId?: string | null; campaignId?: string | null };

export function useBusinessReport(scope: ReportScope = {}, enabled = true) {
  return useQuery({
    queryKey: ["reports", "business", scope],
    queryFn: () =>
      api<BusinessReport>("/reports/business", {
        query: { business_id: scope.businessId, campaign_id: scope.campaignId },
      }),
    enabled,
  });
}

/** A same-origin link the browser downloads with the session cookie. */
export function redemptionsCsvUrl(scope: ReportScope & { status?: string } = {}): string {
  return buildUrl("/reports/business/redemptions.csv", {
    business_id: scope.businessId,
    campaign_id: scope.campaignId,
    status: scope.status,
  });
}

export function useInfluencerReport(enabled = true) {
  return useQuery({
    queryKey: ["reports", "influencer"],
    queryFn: () => api<InfluencerReport>("/reports/influencer"),
    enabled,
  });
}

export function useAdminOverview() {
  return useQuery({ queryKey: ["admin", "overview"], queryFn: () => api<AdminOverview>("/admin/overview") });
}

export function usePublicInfluencer(handle: string) {
  return useQuery({
    queryKey: ["public", "influencer", handle.toLowerCase()],
    queryFn: () => api<PublicInfluencer>(`/public/influencers/${encodeURIComponent(handle)}`),
    retry: (count, err) => !(err instanceof ApiError && err.status === 404) && count < 2,
  });
}
