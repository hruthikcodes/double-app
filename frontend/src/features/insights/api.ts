import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { AreaUse, City, CityUse, Insights, Locality, SystemHealth } from "@/lib/types";

export function useInsights(days: number) {
  return useQuery({
    queryKey: ["admin", "insights", days],
    queryFn: () => api<Insights>("/admin/insights", { query: { days } }),
    placeholderData: keepPreviousData,
  });
}

export function useSystem() {
  return useQuery({ queryKey: ["admin", "system"], queryFn: () => api<SystemHealth>("/admin/system") });
}

// ---- cities and areas ------------------------------------------------------------------------

export function useCityUse() {
  return useQuery({ queryKey: ["admin", "places"], queryFn: () => api<CityUse[]>("/admin/cities") });
}

export function useAreaUse(cityId: string) {
  return useQuery({ queryKey: ["admin", "places", cityId], queryFn: () => api<AreaUse[]>(`/admin/cities/${cityId}/areas`) });
}

/** Forms elsewhere keep the list of places for good, so they're told too. */
function usePlaceChange<Body, Result>(change: (body: Body) => Promise<Result>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: change,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["geo"] });
      return qc.invalidateQueries({ queryKey: ["admin", "places"] });
    },
  });
}

export type PlaceValues = { name: string; state: string };

/** Without an `id` it's a new one. */
export const useSaveCity = (id?: string) =>
  usePlaceChange((body: PlaceValues) => api<City>(id ? `/admin/cities/${id}` : "/admin/cities", { method: id ? "PATCH" : "POST", body }));
export const useSaveArea = (cityId: string, id?: string) =>
  usePlaceChange(({ name }: PlaceValues) =>
    api<Locality>(id ? `/admin/areas/${id}` : `/admin/cities/${cityId}/areas`, { method: id ? "PATCH" : "POST", body: { name } }),
  );
export const useRemovePlace = () =>
  usePlaceChange(({ kind, id }: { kind: "cities" | "areas"; id: string }) => api<void>(`/admin/${kind}/${id}`, { method: "DELETE" }));
