import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { meKey } from "@/features/auth/api";
import { api, ApiError } from "@/lib/api";
import type { AccountType, AgeBracket, ContentRating, InfluencerProfile, Language, Niche, Platform } from "@/lib/types";

export const profileKey = ["influencer", "me"] as const;

export function useMyProfile() {
  return useQuery({
    queryKey: profileKey,
    queryFn: async () => {
      try {
        return await api<InfluencerProfile>("/influencers/me");
      } catch (err) {
        if (err instanceof ApiError && err.code === "no_profile") return null;
        throw err;
      }
    },
  });
}

export type ProfileInput = {
  display_name: string;
  handle: string;
  platform: Platform;
  profile_url?: string | null;
  niches: Niche[];
  follower_count: number;
  bio?: string | null;
  avatar_url?: string | null;
  home_city_id?: string | null;
  account_type: AccountType;
  languages: Language[];
  content_rating: ContentRating;
  median_reach: number | null;
  avg_shares: number | null;
  rate_post_paise: number | null;
  rate_story_paise: number | null;
  rate_reel_paise: number | null;
  payout_upi: string | null;
};

export type AudienceInput = {
  cities: { city_id: string; share_bps: number }[];
  localities: { locality_id: string; share_bps: number }[];
  ages: { bracket: AgeBracket; share_bps: number }[];
};

function useProfileMutation<T>(fn: (body: T) => Promise<InfluencerProfile>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (profile) => {
      qc.setQueryData(profileKey, profile);
      void qc.invalidateQueries({ queryKey: meKey });
    },
  });
}

export const useCreateProfile = () =>
  useProfileMutation((body: ProfileInput) => api<InfluencerProfile>("/influencers/me", { method: "POST", body }));
export const useUpdateProfile = () =>
  useProfileMutation((body: Partial<ProfileInput>) =>
    api<InfluencerProfile>("/influencers/me", { method: "PATCH", body }),
  );
/** They log in on instagram.com, which sends them back to /app/instagram with a code. */
export const useConnectInstagram = () =>
  useMutation({
    mutationFn: () => api<{ url: string }>("/influencers/me/instagram/start", { method: "POST" }),
    onSuccess: ({ url }) => window.location.assign(url),
  });
export const useDisconnectInstagram = () =>
  useProfileMutation(() => api<InfluencerProfile>("/influencers/me/instagram", { method: "DELETE" }));

/** Hands that code to our server. A code works once, so nothing here may send it again. */
export function useInstagramLogin(code: string | null, state: string | null) {
  const qc = useQueryClient();
  return useQuery({
    queryKey: ["instagram-login", code],
    queryFn: async () => {
      const profile = await api<InfluencerProfile>("/influencers/me/instagram", { method: "POST", body: { code, state } });
      qc.setQueryData(profileKey, profile);
      return profile;
    },
    enabled: !!code && !!state,
    staleTime: Infinity,
    retry: false,
    retryOnMount: false,
    refetchOnReconnect: false,
  });
}

export const useSetAudience = () =>
  useProfileMutation((body: AudienceInput) =>
    api<InfluencerProfile>("/influencers/me/audience", { method: "PUT", body }),
  );
export const useUploadInsights = () =>
  useProfileMutation((file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api<InfluencerProfile>("/influencers/me/insights", { method: "POST", body: form });
  });

export const useAddPortfolio = () =>
  useProfileMutation((files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return api<InfluencerProfile>("/influencers/me/portfolio", { method: "POST", body: form });
  });
export const useRemovePortfolio = () =>
  useProfileMutation((imageId: string) => api<InfluencerProfile>(`/influencers/me/portfolio/${imageId}`, { method: "DELETE" }));

export const checkHandle = (handle: string) =>
  api<{ handle: string; available: boolean }>("/influencers/handle-available", { query: { handle } });

export const portfolioUrl = (profileId: string, imageId: string) => `/api/v1/influencers/${profileId}/portfolio/${imageId}`;
export const insightsUrl = (profileId: string) => `/api/v1/influencers/${profileId}/insights`;
