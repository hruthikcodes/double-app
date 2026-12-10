import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { InfluencerBalance, Page, Payout, Statement } from "@/lib/types";

export function useStatement(period: string, businessId?: string) {
  return useQuery({
    queryKey: ["settlements", "statement", period, businessId ?? null],
    queryFn: () => api<Statement>("/settlements/statement", { query: { period, business_id: businessId } }),
    placeholderData: keepPreviousData,
  });
}

export function useBalances(businessId?: string) {
  return useQuery({
    queryKey: ["settlements", "balances", businessId ?? null],
    queryFn: () => api<InfluencerBalance[]>("/settlements/balances", { query: { business_id: businessId } }),
  });
}

export function usePayouts(params: { page: number; businessId?: string; influencerId?: string }) {
  return useQuery({
    queryKey: ["payouts", params],
    queryFn: () =>
      api<Page<Payout>>("/payouts", {
        query: { page: params.page, business_id: params.businessId, influencer_id: params.influencerId },
      }),
    placeholderData: keepPreviousData,
  });
}

export type PayoutInput = {
  influencer_id: string;
  period: string;
  amount_paise: number;
  reference: string;
  paid_at?: string | null;
  note?: string | null;
  business_id?: string;
};

function useInvalidateMoney() {
  const qc = useQueryClient();
  return () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: ["settlements"] }),
      qc.invalidateQueries({ queryKey: ["payouts"] }),
      qc.invalidateQueries({ queryKey: ["reports"] }),
    ]);
}

export function useRecordPayout() {
  const invalidate = useInvalidateMoney();
  return useMutation({
    mutationFn: (body: PayoutInput) => api<Payout>("/payouts", { method: "POST", body }),
    onSuccess: invalidate,
  });
}

export function useConfirmPayout() {
  const invalidate = useInvalidateMoney();
  return useMutation({
    mutationFn: (id: string) => api<Payout>(`/payouts/${id}/confirm`, { method: "POST" }),
    onSuccess: invalidate,
  });
}
