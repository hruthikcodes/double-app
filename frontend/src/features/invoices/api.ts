import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import { formatPeriod } from "@/lib/format";
import type { Invoice, InvoiceListItem, InvoiceStatus, Page } from "@/lib/types";

/** What an invoice covers, in a few words: a launch campaign, a month or one local campaign. */
export function invoiceScope(inv: Pick<Invoice, "launch_campaign_title" | "period">): string {
  return inv.launch_campaign_title ?? (inv.period ? formatPeriod(inv.period) : "Single campaign");
}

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

/** A launch campaign's invoices. The brand sees issued ones; the NextBanyan team also sees drafts. */
export function useLaunchInvoices(campaignId: string, isAdmin: boolean) {
  return useQuery({
    queryKey: ["invoices", "launch", campaignId, isAdmin],
    queryFn: () =>
      api<Page<InvoiceListItem>>(isAdmin ? "/admin/invoices" : "/invoices", {
        query: { launch_campaign_id: campaignId, page_size: 100 },
      }),
  });
}

/** Per-bill fees (business + month and/or campaign), or one launch campaign's finished work. */
export type NewInvoice =
  | { business_id: string; period?: string | null; campaign_id?: string | null; notes?: string | null }
  | { launch_campaign_id: string; notes?: string | null };

export function useCreateInvoice() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: NewInvoice) => api<Invoice>("/admin/invoices", { method: "POST", body }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["launch"] });
      return qc.invalidateQueries({ queryKey: ["invoices"] });
    },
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
      void qc.invalidateQueries({ queryKey: ["launch"] });
      return qc.invalidateQueries({ queryKey: ["invoices"] });
    },
  });
}
