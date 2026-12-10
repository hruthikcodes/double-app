import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { Invoice, InvoiceListItem, InvoiceStatus, Page } from "@/lib/types";

export function useMyInvoices(page: number) {
  return useQuery({
    queryKey: ["invoices", "mine", page],
    queryFn: () => api<Page<InvoiceListItem>>("/invoices", { query: { page } }),
    placeholderData: keepPreviousData,
  });
}

export function useInvoice(id: string) {
  return useQuery({ queryKey: ["invoices", "one", id], queryFn: () => api<Invoice>(`/invoices/${id}`) });
}

export function useAdminInvoices(params: { page: number; status?: InvoiceStatus | ""; businessId?: string }) {
  return useQuery({
    queryKey: ["invoices", "admin", params],
    queryFn: () =>
      api<Page<InvoiceListItem>>("/admin/invoices", {
        query: { page: params.page, status: params.status || undefined, business_id: params.businessId || undefined },
      }),
    placeholderData: keepPreviousData,
  });
}

export function useCreateInvoice() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { business_id: string; period?: string | null; campaign_id?: string | null; notes?: string | null }) =>
      api<Invoice>("/admin/invoices", { method: "POST", body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["invoices"] }),
  });
}

export type InvoiceAction = "issue" | "mark-paid" | "void";

export function useInvoiceAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action }: { id: string; action: InvoiceAction }) =>
      api<Invoice>(`/admin/invoices/${id}/${action}`, { method: "POST" }),
    onSuccess: (invoice) => {
      qc.setQueryData(["invoices", "one", invoice.id], invoice);
      return qc.invalidateQueries({ queryKey: ["invoices"] });
    },
  });
}
