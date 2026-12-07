import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, cleanProfile } from "./client";
import type { Filters, Profile, ProfileField } from "./types";

const STATIC = { staleTime: Infinity, gcTime: Infinity } as const;

export const useProfileSchema = () => useQuery({ queryKey: ["profile-schema"], queryFn: api.profileSchema, ...STATIC });
export const useCategories = () => useQuery({ queryKey: ["categories"], queryFn: api.categories, ...STATIC });
export const useLifeEvents = () => useQuery({ queryKey: ["life-events"], queryFn: api.lifeEvents, ...STATIC });

export function useFieldMap(): Record<string, ProfileField> {
  const { data } = useProfileSchema();
  const map: Record<string, ProfileField> = {};
  for (const f of data ?? []) map[f.attribute] = f;
  return map;
}

// Query keys hold the profile in memory only (TanStack cache, not persisted, not in any URL).
export const useEvaluate = (profile: Profile, filters: Filters, enabled = true) =>
  useQuery({
    queryKey: ["evaluate", cleanProfile(profile), filters],
    queryFn: () => api.evaluate(profile, filters),
    enabled,
    structuralSharing: false, // large response, always replaced wholesale
    placeholderData: keepPreviousData,
  });

export const useFollowUp = (profile: Profile, skipped: string[], enabled = true) =>
  useQuery({
    queryKey: ["follow-up", cleanProfile(profile), skipped],
    queryFn: () => api.followUp(profile, skipped),
    enabled,
    placeholderData: keepPreviousData,
  });

export const useScheme = (slug: string | undefined) =>
  useQuery({ queryKey: ["scheme", slug], queryFn: () => api.scheme(slug!), enabled: !!slug, staleTime: 3_600_000, structuralSharing: false });

export const useExplain = (schemeId: string | undefined, profile: Profile) =>
  useQuery({
    queryKey: ["explain", schemeId, cleanProfile(profile)],
    queryFn: () => api.explain(schemeId!, profile),
    enabled: !!schemeId,
    structuralSharing: false,
    placeholderData: keepPreviousData,
  });
