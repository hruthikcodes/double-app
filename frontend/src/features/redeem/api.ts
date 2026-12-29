import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { CodeLookup, CodeStatus, OfferCode, Page, RedeemBranch, Redemption, RedemptionStatus } from "@/lib/types";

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

// ---- for the NextBanyan team -----------------------------------------------------------------

type Filters<Status> = { q?: string; status?: Status | ""; business_id?: string; influencer_id?: string; page: number };

export function useBills(params: Filters<RedemptionStatus>) {
  return useQuery({
    queryKey: ["admin", "bills", params],
    queryFn: () => api<Page<Redemption>>("/admin/redemptions", { query: params }),
    placeholderData: keepPreviousData,
  });
}

export function useCodes(params: Filters<CodeStatus>) {
  return useQuery({
    queryKey: ["admin", "codes", params],
    queryFn: () => api<Page<OfferCode>>("/admin/codes", { query: params }),
    placeholderData: keepPreviousData,
  });
}

/** Bills change totals, balances and reports, so everything on screen is asked for again. */
function useCorrection<Body, Result = Redemption>(what: "redemptions" | "codes", action: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: Body & { id: string }) => api<Result>(`/admin/${what}/${id}/${action}`, { method: "POST", body }),
    onSuccess: () => qc.invalidateQueries(),
  });
}

export const useReview = () => useCorrection<{ decision: "approve" | "reject"; note: string | null }>("redemptions", "review");
export const useCorrectBill = () =>
  useCorrection<{ bill_number?: string; bill_amount_paise?: number; reason: string }>("redemptions", "correct");
export const useCancelBill = () => useCorrection<{ reason: string }>("redemptions", "cancel");
export const useCancelCode = () => useCorrection<{ reason: string }, OfferCode>("codes", "cancel");

export function useRunVerification() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () =>
      api<{ verified: number; expired_codes: number; campaigns_recomputed: number }>("/admin/jobs/verify", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }),
  });
}
