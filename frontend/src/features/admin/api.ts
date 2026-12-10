import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type {
  AdminBusinessListItem,
  AdminInfluencer,
  AdminInfluencerListItem,
  Branch,
  Business,
  BusinessStatus,
  Page,
  PricingPlan,
  VerificationStatus,
} from "@/lib/types";

export function useAdminInfluencers(params: { status?: VerificationStatus | ""; q?: string; submitted?: boolean; page: number }) {
  return useQuery({
    queryKey: ["admin", "influencers", params],
    queryFn: () =>
      api<Page<AdminInfluencerListItem>>("/admin/influencers", {
        query: { status: params.status || undefined, q: params.q, submitted: params.submitted, page: params.page },
      }),
    placeholderData: keepPreviousData,
  });
}

export function useAdminInfluencer(id: string) {
  return useQuery({ queryKey: ["admin", "influencer", id], queryFn: () => api<AdminInfluencer>(`/admin/influencers/${id}`) });
}

export function useDecideVerification(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { status: "verified" | "rejected"; note?: string }) =>
      api<AdminInfluencer>(`/admin/influencers/${id}/verification`, { method: "POST", body }),
    onSuccess: (data) => {
      qc.setQueryData(["admin", "influencer", id], data);
      void qc.invalidateQueries({ queryKey: ["admin", "influencers"] });
    },
  });
}


export function useAdminBusinesses(params: { q?: string; status?: BusinessStatus | ""; page: number }) {
  return useQuery({
    queryKey: ["admin", "businesses", params],
    queryFn: () =>
      api<Page<AdminBusinessListItem>>("/admin/businesses", {
        query: { q: params.q, status: params.status || undefined, page: params.page },
      }),
    placeholderData: keepPreviousData,
  });
}

export function useAdminBusiness(id: string | null) {
  return useQuery({
    queryKey: ["admin", "business", id],
    queryFn: () => api<Business>(`/businesses/${id}`),
    enabled: !!id,
  });
}

export function useSetBusinessStatus() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, status }: { id: string; status: BusinessStatus }) =>
      api<Business>(`/admin/businesses/${id}/status`, { method: "PATCH", body: { status } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
}

export function useSetPricingPlan() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, pricing_plan }: { id: string; pricing_plan: PricingPlan }) =>
      api<Branch>(`/admin/branches/${id}/pricing-plan`, { method: "PATCH", body: { pricing_plan } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
}

export type AdminCreateBusinessInput = {
  owner_email: string;
  owner_name: string;
  owner_phone?: string | null;
  business: { name: string; category: string; description?: string | null };
  branch: { name: string; address: string; locality_id: string };
};

export function useAdminCreateBusiness() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: AdminCreateBusinessInput) =>
      api<{ business: Business; owner_email: string; temporary_password: string }>("/admin/businesses", {
        method: "POST",
        body,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "businesses"] }),
  });
}

/** Active businesses for pickers (e.g. "Which business is this managed campaign for?"). */
export function useBusinessOptions() {
  return useQuery({
    queryKey: ["admin", "businesses", "options"],
    queryFn: () => api<Page<AdminBusinessListItem>>("/admin/businesses", { query: { status: "active", page_size: 100 } }),
  });
}
