import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { MoneyKind, MoneyPage, OnlinePaymentRow, OwedRow, Page } from "@/lib/types";

export type MoneyFilters = { kind?: MoneyKind | ""; q?: string; start?: string; end?: string; page: number };

export function useMoney(filters: MoneyFilters) {
  return useQuery({
    queryKey: ["admin", "money", filters],
    queryFn: () => api<MoneyPage>("/admin/money", { query: filters }),
    placeholderData: keepPreviousData,
  });
}

export function useOwed() {
  return useQuery({ queryKey: ["admin", "money", "owed"], queryFn: () => api<OwedRow[]>("/admin/money/owed") });
}

export function useOnlinePayments(params: { refund_due: boolean; page: number }) {
  return useQuery({
    queryKey: ["admin", "money", "online", params],
    queryFn: () => api<Page<OnlinePaymentRow>>("/admin/money/online", { query: params }),
    placeholderData: keepPreviousData,
  });
}

/** Balances, invoices, campaigns and reports all follow from payments, so everything is asked for again. */
function useMoneyAction<Body>(path: (body: Body) => string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: Body) => api<void>(path(body), { method: "POST", body }),
    onSuccess: () => qc.invalidateQueries(),
  });
}

export const useUndoPayment = (kind: MoneyKind, id: string) => useMoneyAction<{ reason: string }>(() => `/admin/money/${kind}/${id}/undo`);
export const useRefundDone = (id: string) => useMoneyAction<{ reference: string }>(() => `/admin/money/online/${id}/refunded`);
