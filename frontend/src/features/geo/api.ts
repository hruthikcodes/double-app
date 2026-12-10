import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { City, Locality } from "@/lib/types";

export function useCities() {
  return useQuery({ queryKey: ["geo", "cities"], queryFn: () => api<City[]>("/geo/cities"), staleTime: Infinity });
}

export function useLocalities(cityId?: string | null) {
  return useQuery({
    queryKey: ["geo", "localities", cityId ?? "all"],
    queryFn: () => api<Locality[]>("/geo/localities", { query: { city_id: cityId ?? undefined } }),
    staleTime: Infinity,
  });
}
