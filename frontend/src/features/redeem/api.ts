import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { CodeLookup, Page, RedeemBranch, Redemption, RedemptionStatus } from "@/lib/types";

export function useRedeemBranches() {
  return useQuery({ queryKey: ["redeem", "branches"], queryFn: () => api<RedeemBranch[]>("/redeem/branches") });
}

export function useLookup() {
  return useMutation({
    mutationFn: (body: { branch_id: string; code: string }) => api<CodeLookup>("/redeem/lookup", { method: "POST", body }),
  });
}

export function useRedeem() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { branch_id: string; code: string; bill_number: string; bill_amount_paise: number }) =>
      api<Redemption>("/redeem", { method: "POST", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["redeem", "today"] }),
  });
}

export function useToday(branchId: string | null) {
  return useQuery({
    queryKey: ["redeem", "today", branchId],
    queryFn: () => api<Redemption[]>("/redeem/today", { query: { branch_id: branchId } }),
    enabled: !!branchId,
    refetchInterval: 60_000,
  });
}

export function useRefund() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, note }: { id: string; note?: string | null }) =>
      api<Redemption>(`/redemptions/${id}/refund`, { method: "POST", body: { note: note ?? null } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["redeem", "today"] }),
  });
}

export function useAdminRedemptions(params: { status: RedemptionStatus | ""; page: number }) {
  return useQuery({
    queryKey: ["admin", "redemptions", params],
    queryFn: () =>
      api<Page<Redemption>>("/admin/redemptions", { query: { status: params.status || undefined, page: params.page } }),
    placeholderData: keepPreviousData,
  });
}

export function useReview() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, decision, note }: { id: string; decision: "approve" | "reject"; note?: string | null }) =>
      api<Redemption>(`/admin/redemptions/${id}/review`, { method: "POST", body: { decision, note: note ?? null } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "redemptions"] }),
  });
}

export function useRunVerification() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      api<{ verified: number; expired_codes: number; campaigns_recomputed: number }>("/admin/jobs/verify", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
}
