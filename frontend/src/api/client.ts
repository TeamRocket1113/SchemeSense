import { currentLang } from "../i18n";
import type * as T from "./types";

// Relative URLs: the dev/preview server proxies /api to the backend. VITE_API_BASE overrides it.
export const API_BASE: string = (import.meta.env.VITE_API_BASE as string | undefined) ?? "";

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: unknown) {
    super(message);
  }
}

/** Every request names the display language; only labels and templates depend on it, never decisions. */
export function withLang(path: string): string {
  return `${path}${path.includes("?") ? "&" : "?"}lang=${currentLang()}`;
}

async function request<R>(path: string, init?: RequestInit): Promise<R> {
  const res = await fetch(`${API_BASE}${withLang(path)}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail: unknown;
    try { detail = await res.json(); } catch { /* not JSON */ }
    throw new ApiError(res.status, `Request failed (${res.status})`, detail);
  }
  return res.json() as Promise<R>;
}

const get = <R,>(path: string) => request<R>(path);
// Anything carrying a profile or household is a POST body, never a query string (privacy rule 19).
const post = <R,>(path: string, body: unknown) => request<R>(path, { method: "POST", body: JSON.stringify(body) });

/** Drop empty values so a missing attribute stays missing (UNKNOWN), never defaulted. */
export function cleanProfile<P extends T.Profile>(p: P): P {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(p)) {
    if (v === undefined || v === null || v === "") continue;
    if (typeof v === "number" && Number.isNaN(v)) continue;
    out[k] = v;
  }
  return out as P;
}

export const api = {
  profileSchema: () => get<T.ProfileField[]>("/api/meta/profile-schema"),
  states: () => get<T.StateValue[]>("/api/states"),
  categories: () => get<T.FilterValue[]>("/api/categories"),
  lifeEvents: () => get<T.LifeEvent[]>("/api/life-events"),
  applyLifeEvent: (id: string, profile: T.Profile) =>
    post<T.LifeEventApply>(`/api/life-events/${encodeURIComponent(id)}/apply`, { profile: cleanProfile(profile) }),

  evaluate: (profile: T.Profile, filters?: T.Filters) =>
    post<T.EvaluateResponse>("/api/eligibility/evaluate", { profile: cleanProfile(profile), filters }),
  explain: (schemeId: string, profile: T.Profile) =>
    post<T.ExplainResponse>(`/api/eligibility/explain/${encodeURIComponent(schemeId)}`, { profile: cleanProfile(profile) }),
  whatIf: (profile: T.Profile, changes: Record<string, unknown>) =>
    post<T.WhatIfResponse>("/api/eligibility/what-if", { profile: cleanProfile(profile), changes }),
  suggestions: (profile: T.Profile) =>
    post<T.SuggestionsResponse>("/api/eligibility/what-if/suggestions", { profile: cleanProfile(profile) }),
  followUp: (profile: T.Profile, skipped: string[]) =>
    post<T.FollowUpResponse>("/api/eligibility/follow-up", { profile: cleanProfile(profile), skipped }),

  schemes: (params: URLSearchParams) =>
    get<{ items: T.SchemeSummary[]; total: number; page: number; page_size: number }>(`/api/schemes?${params}`),
  scheme: (idOrSlug: string) => get<T.SchemeDetail>(`/api/schemes/${encodeURIComponent(idOrSlug)}`),
  search: (params: URLSearchParams) => get<T.SearchResponse>(`/api/search?${params}`),
  checklist: (schemeIds: string[]) => post<T.ChecklistResponse>("/api/checklist", { scheme_ids: schemeIds }),

  combination: (schemeIds: string[]) =>
    post<T.CombinationResponse>("/api/scholarships/combination", { scheme_ids: schemeIds }),
  unlocks: (schemeIds: string[]) => post<T.UnlocksResponse>("/api/graph/unlocks", { scheme_ids: schemeIds }),
  subgraph: (schemeIds: string[]) => post<T.SubgraphResponse>("/api/graph/subgraph", { scheme_ids: schemeIds }),

  householdEvaluate: (household: T.Household, skipped: { attribute: string; member_id: string | null }[]) =>
    post<T.HouseholdEvaluateResponse>("/api/household/evaluate", {
      household: { shared: cleanProfile(household.shared), members: household.members.map((m) => cleanProfile(m)) },
      filters: household.shared.state ? { state: household.shared.state } : undefined,
      skipped,
    }),
  householdChecklist: (selections: { member_id: string; scheme_id: string }[]) =>
    post<T.ChecklistResponse>("/api/household/checklist", { selections }),

  translationStatus: () => get<T.TranslatorStatus>("/api/translate/status"),
  translateSections: (sectionIds: string[], target: "hi" | "ta") =>
    post<T.SectionTranslation[]>("/api/translate/sections", { section_ids: sectionIds, target_language: target }),
};

export type ChatEvent =
  | { event: "meta"; data: { intent: string } }
  | { event: "token"; data: { text: string } }
  | { event: "final"; data: T.ChatFinal }
  | { event: "error"; data: { message: string } };

/** POST /api/chat and yield its Server-Sent Events. */
export async function* streamChat(body: unknown, signal?: AbortSignal): AsyncGenerator<ChatEvent> {
  const res = await fetch(`${API_BASE}${withLang("/api/chat")}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) throw new ApiError(res.status, `Chat failed (${res.status})`);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    let idx: number;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const block = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      let event = "message";
      let data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (data) yield { event, data: JSON.parse(data) } as ChatEvent;
    }
  }
}
