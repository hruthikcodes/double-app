import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { meKey } from "@/features/auth/api";
import { api, ApiError } from "@/lib/api";
import type { Branch, Business, BusinessCategory, Staff } from "@/lib/types";

export const businessKey = ["business", "me"] as const;

/** The signed-in owner's business (null before onboarding). Owners only: admins pass `enabled: false`. */
export function useMyBusiness({ enabled = true }: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: businessKey,
    enabled,
    queryFn: async () => {
      try {
        return await api<Business>("/businesses/me");
      } catch (err) {
        if (err instanceof ApiError && err.code === "no_business") return null;
        throw err;
      }
    },
  });
}

export type BusinessInput = {
  name: string;
  category: BusinessCategory;
  description?: string | null;
  logo_url?: string | null;
  gstin?: string | null;
};
export type BranchInput = { name: string; address: string; locality_id: string };

function useInvalidateBusiness() {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: ["business"] });
    void qc.invalidateQueries({ queryKey: meKey });
  };
}

export function useCreateBusiness() {
  const invalidate = useInvalidateBusiness();
  return useMutation({
    mutationFn: (body: BusinessInput) => api<Business>("/businesses", { method: "POST", body }),
    onSuccess: invalidate,
  });
}

export function useUpdateBusiness(id: string) {
  const invalidate = useInvalidateBusiness();
  return useMutation({
    mutationFn: (body: Partial<BusinessInput>) => api<Business>(`/businesses/${id}`, { method: "PATCH", body }),
    onSuccess: invalidate,
  });
}

export function useAddBranch(businessId: string) {
  const invalidate = useInvalidateBusiness();
  return useMutation({
    mutationFn: (body: BranchInput) => api<Branch>(`/businesses/${businessId}/branches`, { method: "POST", body }),
    onSuccess: invalidate,
  });
}

export function useUpdateBranch() {
  const invalidate = useInvalidateBusiness();
  return useMutation({
    mutationFn: ({ id, ...body }: Partial<BranchInput> & { id: string; is_active?: boolean }) =>
      api<Branch>(`/branches/${id}`, { method: "PATCH", body }),
    onSuccess: invalidate,
  });
}

export function useStaff(businessId?: string) {
  return useQuery({
    queryKey: ["business", businessId, "staff"],
    queryFn: () => api<Staff[]>(`/businesses/${businessId}/staff`),
    enabled: !!businessId,
  });
}

export function useAddStaff(businessId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { email: string; full_name: string; password: string; branch_ids: string[] }) =>
      api<Staff>(`/businesses/${businessId}/staff`, { method: "POST", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["business", businessId, "staff"] }),
  });
}

export function useUpdateStaff(businessId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: { id: string; branch_ids?: string[]; is_active?: boolean; password?: string; full_name?: string }) =>
      api<Staff>(`/businesses/${businessId}/staff/${id}`, { method: "PATCH", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["business", businessId, "staff"] }),
  });
}

export function useRemoveStaff(businessId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<void>(`/businesses/${businessId}/staff/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["business", businessId, "staff"] }),
  });
}

/** Any business the current user may see (their own, or any for admins). */
export function useBusinessById(id: string | null | undefined) {
  return useQuery({
    queryKey: ["business", "byId", id],
    queryFn: () => api<Business>(`/businesses/${id}`),
    enabled: !!id,
  });
}
