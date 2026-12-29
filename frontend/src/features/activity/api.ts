import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api, buildUrl } from "@/lib/api";
import type { ActivityArea, ActivityEntry, Page } from "@/lib/types";

export type ActivityFilters = {
  area?: ActivityArea | "";
  by?: "team" | "people" | "system" | "";
  user_id?: string;
  business_id?: string;
  creator_id?: string;
  q?: string;
  start?: string;
  end?: string;
};

export function useActivity(filters: ActivityFilters, page = 1, pageSize = 20) {
  return useQuery({
    queryKey: ["admin", "activity", filters, page, pageSize],
    queryFn: () => api<Page<ActivityEntry>>("/admin/activity", { query: { ...filters, page, page_size: pageSize } }),
    placeholderData: keepPreviousData,
  });
}

/** A same-origin link the browser downloads with the session cookie. */
export const activityCsvUrl = (filters: ActivityFilters) => buildUrl("/admin/activity/download.csv", filters);
