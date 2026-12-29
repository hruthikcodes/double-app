import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { OnlinePayment } from "@/lib/types";

const LOOK_FOR_MS = 30_000;

/** Opens Razorpay's payment page in place of ours. They come back to /payments/<id>. */
function useOpenPayPage<Body = void>(path: string) {
  return useMutation({
    mutationFn: (body: Body) => api<{ url: string }>(path, { method: "POST", body }),
    onSuccess: ({ url }) => window.location.assign(url),
  });
}

export const usePayInvoice = (id: string) => useOpenPayPage(`/invoices/${id}/pay`);
export const usePayCampaign = (id: string) => useOpenPayPage<{ amount_paise: number }>(`/launch/campaigns/${id}/pay`);
export const useTestPayment = () => useOpenPayPage("/admin/connections/razorpay/test");

/** How a payment went. Keeps asking for a while (`looking`), because the money can take a moment. */
export function usePaymentResult(id: string) {
  const qc = useQueryClient();
  const [looking, setLooking] = useState(true);
  useEffect(() => {
    const timer = setTimeout(() => setLooking(false), LOOK_FOR_MS);
    return () => clearTimeout(timer);
  }, []);
  const result = useQuery({
    queryKey: ["payment", id],
    queryFn: async () => {
      const payment = await api<OnlinePayment>(`/payments/${id}/check`, { method: "POST" });
      if (payment.status === "paid") {
        void qc.invalidateQueries({ queryKey: ["invoices"] });
        void qc.invalidateQueries({ queryKey: ["launch"] });
      }
      return payment;
    },
    refetchInterval: ({ state }) => (looking && state.data?.status === "open" ? 3000 : false),
    refetchOnWindowFocus: ({ state }) => state.data?.status !== "paid",
  });
  return { result, looking };
}
