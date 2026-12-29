import { useMutation, useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";

export type Pricing = { fee_per_bill_paise: number; fee_cap_paise: number };

/** Pilot defaults, shown until the live values arrive (BRIEF §1.3). */
export const PILOT_PRICING: Pricing = { fee_per_bill_paise: 3000, fee_cap_paise: 150000 };

export function usePricing(): Pricing {
  const q = useQuery({
    queryKey: ["public", "pricing"],
    queryFn: () => api<Pricing>("/public/pricing"),
    staleTime: 10 * 60_000,
  });
  return q.data ?? PILOT_PRICING;
}

/** NextBanyan's fee for `bills` verified bills in one campaign, with the cap applied. */
export function campaignFee(bills: number, p: Pricing): number {
  return Math.min(bills * p.fee_per_bill_paise, p.fee_cap_paise);
}

export type LeadInput = {
  name: string;
  email: string;
  phone?: string | null;
  business_name?: string | null;
  city?: string | null;
  message?: string | null;
};

export function useCreateLead() {
  return useMutation({
    mutationFn: (body: LeadInput) => api<{ message: string }>("/leads", { method: "POST", body }),
  });
}
