import { useMutation, useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { IssuedCode, Offer } from "@/lib/types";

export function useOffer(slug: string) {
  return useQuery({ queryKey: ["offer", slug], queryFn: () => api<Offer>(`/offers/${slug}`), retry: false });
}

export function useIssueCode(slug: string) {
  return useMutation({
    mutationFn: (phone: string | null) =>
      api<IssuedCode>(`/offers/${slug}/codes`, { method: "POST", body: phone ? { phone } : {} }),
  });
}

export function useCodeStatus(slug: string, code: string | null) {
  return useQuery({
    queryKey: ["offer", slug, "code", code],
    queryFn: () => api<IssuedCode>(`/offers/${slug}/codes/${code}`),
    enabled: !!code,
    retry: false,
    refetchInterval: 30_000,
  });
}

/** The issued code is kept on the device so a refresh shows the same code (BRIEF §7.5). */
type Stored = { code: string; expires_at: string; issued_at: string };
const key = (slug: string) => `double:code:${slug}`;

export function loadStoredCode(slug: string): Stored | null {
  try {
    const raw = localStorage.getItem(key(slug));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Stored;
    return typeof parsed.code === "string" && typeof parsed.expires_at === "string" ? parsed : null;
  } catch {
    return null;
  }
}

export function storeCode(slug: string, code: IssuedCode) {
  try {
    localStorage.setItem(key(slug), JSON.stringify({ code: code.code, expires_at: code.expires_at, issued_at: code.issued_at }));
  } catch {
    // Private mode or storage full: the code is still shown on screen.
  }
}

export function forgetCode(slug: string) {
  try {
    localStorage.removeItem(key(slug));
  } catch {
    // ignore
  }
}
