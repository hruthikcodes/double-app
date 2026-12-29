import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError } from "@/lib/api";
import type {
  AdminBusinessListItem,
  AdminInfluencer,
  AdminInfluencerListItem,
  Branch,
  Business,
  BusinessStatus,
  Connection,
  CreatorEarnings,
  Lead,
  LeadStatus,
  Page,
  PlatformSetting,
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

/** What a creator earned, as they see it themselves. */
export function useCreatorEarnings(id: string) {
  return useQuery({
    queryKey: ["admin", "influencer", id, "earnings"],
    queryFn: () => api<CreatorEarnings>(`/admin/influencers/${id}/earnings`),
  });
}

function useDecision<Body extends object>(id: string, what: "verification" | "ownership") {
  const qc = useQueryClient();
  const key = ["admin", "influencer", id];
  return useMutation({
    mutationFn: (body: Body) =>
      api<AdminInfluencer>(`/admin/influencers/${id}/${what}`, {
        method: "POST",
        body: { ...body, review_key: qc.getQueryData<AdminInfluencer>(key)?.review_key },
      }),
    onSuccess: (data) => {
      qc.setQueryData(key, data);
      void qc.invalidateQueries({ queryKey: ["admin", "influencers"] });
    },
    onError: (e) => {
      if (e instanceof ApiError && e.code === "profile_changed") void qc.invalidateQueries({ queryKey: key });
    },
  });
}

export const useDecideVerification = (id: string) =>
  useDecision<{ status: "verified" | "rejected"; note?: string }>(id, "verification");
export const useDecideOwnership = (id: string) => useDecision<{ verified: boolean }>(id, "ownership");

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

function useBusinessChanged() {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: ["admin"] });
    return qc.invalidateQueries({ queryKey: ["business"] });
  };
}

export function useSetBusinessStatus(id: string) {
  return useMutation({
    mutationFn: (status: BusinessStatus) => api<Business>(`/admin/businesses/${id}/status`, { method: "PATCH", body: { status } }),
    onSuccess: useBusinessChanged(),
  });
}

export function useSetPricingPlan() {
  return useMutation({
    mutationFn: ({ id, pricing_plan }: { id: string; pricing_plan: PricingPlan }) =>
      api<Branch>(`/admin/branches/${id}/pricing-plan`, { method: "PATCH", body: { pricing_plan } }),
    onSuccess: useBusinessChanged(),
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
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
}

/** Active businesses for pickers (e.g. "Which business is this managed campaign for?"). Admins only:
 * pass `enabled: false` in screens other roles share, so they never call the admin endpoint. */
export function useBusinessOptions({ enabled = true }: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: ["admin", "businesses", "options"],
    queryFn: () => api<Page<AdminBusinessListItem>>("/admin/businesses", { query: { status: "active", page_size: 100 } }),
    enabled,
  });
}

export function useConnections() {
  return useQuery({ queryKey: ["admin", "connections"], queryFn: () => api<Connection[]>("/admin/connections") });
}

export const useSendTestEmail = () =>
  useMutation({ mutationFn: () => api<{ message: string }>("/admin/connections/email/test", { method: "POST" }) });

export function useSettings() {
  return useQuery({ queryKey: ["admin", "settings"], queryFn: () => api<PlatformSetting[]>("/admin/settings") });
}

export function useUpdateSettings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (values: Record<string, number>) =>
      api<PlatformSetting[]>("/admin/settings", { method: "PATCH", body: { values } }),
    onSuccess: (data) => qc.setQueryData(["admin", "settings"], data),
  });
}

export function useLeads(params: { page: number; q?: string; status?: LeadStatus | "" }) {
  return useQuery({
    queryKey: ["admin", "leads", params],
    queryFn: () => api<Page<Lead>>("/admin/leads", { query: params }),
    placeholderData: keepPreviousData,
  });
}

export function useUpdateLead() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string; status?: LeadStatus; notes?: string | null }) =>
      api<Lead>(`/admin/leads/${id}`, { method: "PATCH", body }),
    onSuccess: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: ["admin", "leads"] }),
        qc.invalidateQueries({ queryKey: ["admin", "overview"] }),
      ]),
  });
}
