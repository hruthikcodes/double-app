import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { meKey } from "@/features/auth/api";
import { api } from "@/lib/api";
import type { Account, AccountListItem, Notification, Page, Role } from "@/lib/types";

const one = (id: string) => ["admin", "accounts", "one", id];

export type AccountSort = "newest" | "last_login" | "name";

export function useAccounts(params: { q: string; role: Role | ""; active: string; sort: AccountSort | ""; page: number }) {
  return useQuery({
    queryKey: ["admin", "accounts", "list", params],
    queryFn: () =>
      api<Page<AccountListItem>>("/admin/users", {
        query: { q: params.q, role: params.role, is_active: params.active, sort: params.sort, page: params.page },
      }),
    placeholderData: keepPreviousData,
  });
}

export function useAccount(id: string) {
  return useQuery({ queryKey: one(id), queryFn: () => api<Account>(`/admin/users/${id}`) });
}

/** What NextBanyan told this person. */
export function useAccountNotifications(id: string, page: number) {
  return useQuery({
    queryKey: ["admin", "accounts", "notifications", id, page],
    queryFn: () => api<Page<Notification>>(`/admin/users/${id}/notifications`, { query: { page, page_size: 5 } }),
    placeholderData: keepPreviousData,
  });
}

function useAccountAction<Body, Result>(action: (body: Body) => Promise<Result>, onDone?: (result: Result) => void) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: action,
    onSuccess: (result) => {
      onDone?.(result);
      void qc.invalidateQueries({ queryKey: ["admin", "accounts"] });
      void qc.invalidateQueries({ queryKey: ["admin", "activity"] });
    },
  });
}

function useAccountChange<Body>(id: string, change: (body: Body) => Promise<Account>) {
  const qc = useQueryClient();
  return useAccountAction(change, (account) => {
    qc.setQueryData(one(id), account);
    if (account.is_you) void qc.invalidateQueries({ queryKey: meKey });
  });
}

export type AccountDetails = { full_name?: string; phone?: string | null; email?: string; your_password?: string };
export const useUpdateDetails = (id: string) =>
  useAccountChange(id, (body: AccountDetails) => api<Account>(`/admin/users/${id}`, { method: "PATCH", body }));
export const useSetActive = (id: string) =>
  useAccountChange(id, (body: { is_active: boolean; reason: string | null }) =>
    api<Account>(`/admin/users/${id}/status`, { method: "POST", body }),
  );
export const useSignOut = (id: string) =>
  useAccountChange(id, () => api<Account>(`/admin/users/${id}/sign-out`, { method: "POST" }));

export const usePasswordLink = (id: string) =>
  useAccountAction((your_password: string) =>
    api<{ url: string; expires_at: string }>(`/admin/users/${id}/password-link`, { method: "POST", body: { your_password } }),
  );

export type Message = { title: string; body: string };
export const useSendMessage = (id: string) =>
  useAccountAction((body: Message) => api<void>(`/admin/users/${id}/message`, { method: "POST", body }));
export const useMessageEveryone = () =>
  useAccountAction((body: Message & { role: Role | null; your_password: string }) =>
    api<{ people: number }>("/admin/users/messages", { method: "POST", body }),
  );

export type NewAccount = {
  role: Role;
  full_name: string;
  email: string;
  phone: string | null;
  branch_ids: string[];
  your_password: string | null;
};
export const useCreateAccount = () =>
  useAccountAction((body: NewAccount) =>
    api<{ account: Account; temporary_password: string }>("/admin/users", { method: "POST", body }),
  );

export function useDeleteAccount(id: string) {
  const qc = useQueryClient();
  return useAccountAction(
    (your_password: string) => api<void>(`/admin/users/${id}/delete`, { method: "POST", body: { your_password } }),
    () => qc.removeQueries({ queryKey: one(id) }),
  );
}
