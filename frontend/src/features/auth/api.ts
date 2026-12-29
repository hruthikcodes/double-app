import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, ApiError } from "@/lib/api";
import { rememberedPage, rememberPage, showing, switchedTo } from "@/lib/session";
import type { Me, Role } from "@/lib/types";

export const meKey = ["me"] as const;

/** Current session. Resolves to `null` when logged out (no error state for 401). */
export function useMe() {
  return useQuery({
    queryKey: meKey,
    queryFn: async () => {
      try {
        const me = await api<Me>("/auth/me");
        showing(me.user.id);
        return me;
      } catch (err) {
        if (!(err instanceof ApiError && err.status === 401)) throw err;
        showing(null);
        return null;
      }
    },
    staleTime: 60_000,
  });
}

function useSessionMutation<TBody>(path: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: TBody) => api<Me>(path, { method: "POST", body }),
    onSuccess: (me) => {
      switchedTo(me.user.id);
      qc.clear();
      qc.setQueryData(meKey, me);
    },
  });
}

export const useLogin = () => useSessionMutation<{ email: string; password: string }>("/auth/login");
export const useSignup = () =>
  useSessionMutation<{ email: string; password: string; full_name: string; role: Extract<Role, "business_owner" | "influencer">; phone?: string }>(
    "/auth/signup",
  );

export function useLogout() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api<void>("/auth/logout", { method: "POST" }),
    onSettled: () => {
      switchedTo(null);
      qc.clear();
      qc.setQueryData(meKey, null);
    },
  });
}

/** For admins: this browser uses someone's account for a while. Starts at `then`, or their home. */
export function useOpenAccount() {
  return useMutation({
    mutationFn: ({ id }: { id: string; then?: string }) => api<Me>(`/admin/users/${id}/open`, { method: "POST" }),
    onSuccess: (me, { then }) => {
      rememberPage();
      switchedTo(me.user.id);
      window.location.assign(then ?? homePath(me)); // a fresh page, so nothing of ours is left on it
    },
  });
}

/** Back to the admin's own account and the page they came from, or to the login page if they've been
 * logged out meanwhile. */
export function useCloseAccount() {
  const opened = useMe().data?.user.id;
  return useMutation({
    mutationFn: async () => {
      try {
        return await api<Me>("/auth/refresh", { method: "POST" });
      } catch (err) {
        if (!(err instanceof ApiError && err.status === 401)) throw err;
        await api<void>("/auth/logout", { method: "POST" });
        return null;
      }
    },
    onSuccess: (me) => {
      switchedTo(me?.user.id ?? null);
      window.location.assign(!me ? "/login" : (rememberedPage() ?? (opened ? `/admin/users/${opened}` : "/admin")));
    },
  });
}

export function useUpdateAccount() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { full_name?: string; phone?: string | null }) =>
      api<Me>("/auth/me", { method: "PATCH", body }),
    onSuccess: (me) => qc.setQueryData(meKey, me),
  });
}

export function useChangePassword() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: { current_password: string; new_password: string }) =>
      api<Me>("/auth/change-password", { method: "POST", body }),
    onSuccess: (me) => qc.setQueryData(meKey, me),
  });
}

function useMeMutation<TBody>(path: string, method: "PATCH" | "DELETE") {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: TBody) => api<Me>(path, { method, body }),
    onSuccess: (me) => qc.setQueryData(meKey, me),
  });
}

export const useSwitchUpdates = () => useMeMutation<{ email_on?: boolean; whatsapp_on?: boolean }>("/auth/me/updates", "PATCH");
export const useDisconnectWhatsapp = () => useMeMutation<void>("/auth/me/whatsapp", "DELETE");
export const useSendConfirmation = () =>
  useMutation({ mutationFn: () => api<{ message: string }>("/auth/me/confirm-email", { method: "POST" }) });
export const useConnectWhatsapp = () => useMutation({ mutationFn: () => api<{ url: string }>("/auth/me/whatsapp", { method: "POST" }) });

export const confirmEmail = (token: string) => api<void>("/auth/confirm-email", { method: "POST", body: { token } });
export const unsubscribe = (token: string) => api<void>("/public/unsubscribe", { method: "POST", query: { token } });

export const forgotPassword = (email: string) =>
  api<{ message: string }>("/auth/forgot-password", { method: "POST", body: { email } });
export const resetPassword = (token: string, new_password: string) =>
  api<void>("/auth/reset-password", { method: "POST", body: { token, new_password } });

export function homePath(me: Me): string {
  switch (me.user.role) {
    case "admin":
      return "/admin";
    case "business_staff":
      return "/redeem";
    case "business_owner":
      return me.business ? "/app/dashboard" : "/app/onboarding/business";
    case "influencer":
      return me.influencer?.submitted_at && (me.influencer.has_audience || me.influencer.account_type === "designer")
        ? "/app/dashboard"
        : "/app/onboarding/influencer";
  }
}
