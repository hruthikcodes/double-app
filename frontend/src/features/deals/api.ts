import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { Deal, DealDetail, DealStatus, Page } from "@/lib/types";

export function useDeals(params: { status?: DealStatus | ""; page: number; campaign_id?: string }) {
  return useQuery({
    queryKey: ["deals", "list", params],
    queryFn: () =>
      api<Page<Deal>>("/deals", {
        query: { status: params.status || undefined, page: params.page, campaign_id: params.campaign_id },
      }),
    placeholderData: keepPreviousData,
  });
}

export function useDeal(id: string) {
  return useQuery({ queryKey: ["deals", id], queryFn: () => api<DealDetail>(`/deals/${id}`) });
}

export type ProposeInput = {
  influencer_id: string;
  commission_bps?: number;
  budget_paise?: number | null;
  message?: string | null;
};

export function usePropose(campaignId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: ProposeInput) => api<Deal>(`/campaigns/${campaignId}/deals`, { method: "POST", body }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["campaigns", campaignId] });
      void qc.invalidateQueries({ queryKey: ["deals"] });
    },
  });
}

type DealAction = "accept" | "decline" | "withdraw" | "end" | "counter";
export type DealActionInput = {
  action: DealAction;
  message?: string | null;
  commission_bps?: number;
  budget_paise?: number | null;
};

export function useDealAction(id: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ action, ...body }: DealActionInput) =>
      api<DealDetail>(`/deals/${id}/${action}`, { method: "POST", body }),
    onSuccess: (data) => {
      qc.setQueryData(["deals", id], data);
      void qc.invalidateQueries({ queryKey: ["deals", "list"] });
      void qc.invalidateQueries({ queryKey: ["campaigns"] });
      void qc.invalidateQueries({ queryKey: ["notifications"] });
    },
  });
}

export const DEAL_STATUS_TEXT: Record<DealStatus, string> = {
  proposed: "Proposal sent",
  countered: "Counter-offer",
  accepted: "Live",
  declined: "Declined",
  withdrawn: "Withdrawn",
  ended: "Ended",
};
