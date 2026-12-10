import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { meKey } from "@/features/auth/api";
import { api } from "@/lib/api";
import type { Notification, Page } from "@/lib/types";

export function useUnreadCount(enabled = true) {
  return useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: () => api<{ count: number }>("/notifications/unread-count"),
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
    enabled,
  });
}

export function useNotifications(page: number) {
  return useQuery({
    queryKey: ["notifications", "list", page],
    queryFn: () => api<Page<Notification>>("/notifications", { query: { page, page_size: 20 } }),
  });
}

export function useMarkRead() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (ids?: string[]) => api<{ count: number }>("/notifications/read", { method: "POST", body: { ids: ids ?? null } }),
    onSuccess: (data) => {
      qc.setQueryData(["notifications", "unread"], data);
      void qc.invalidateQueries({ queryKey: ["notifications", "list"] });
      void qc.invalidateQueries({ queryKey: meKey });
    },
  });
}
