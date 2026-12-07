import { useSyncExternalStore } from "react";
import type { Household, Profile } from "../api/types";

/**
 * Tiny sessionStorage-backed stores (privacy rule 19): profiles, households, checklists and chat
 * live only in this browser tab's session and are never sent anywhere except in POST bodies.
 */
type Listener = () => void;

export type Store<T> = {
  get: () => T;
  set: (next: T | ((prev: T) => T)) => void;
  subscribe: (l: Listener) => () => void;
  reset: () => void;
};

function readSession<T>(key: string, initial: T): T {
  try {
    const raw = sessionStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : initial;
  } catch {
    return initial;
  }
}

export function createSessionStore<T>(key: string, initial: T): Store<T> {
  let value = readSession(key, initial);
  const listeners = new Set<Listener>();
  const emit = () => listeners.forEach((l) => l());
  return {
    get: () => value,
    set: (next) => {
      value = typeof next === "function" ? (next as (p: T) => T)(value) : next;
      try { sessionStorage.setItem(key, JSON.stringify(value)); } catch { /* storage unavailable */ }
      emit();
    },
    subscribe: (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    reset: () => {
      value = initial;
      try { sessionStorage.removeItem(key); } catch { /* storage unavailable */ }
      emit();
    },
  };
}

export function useStore<T>(store: Store<T>): [T, Store<T>["set"]] {
  const v = useSyncExternalStore(store.subscribe, store.get, store.get);
  return [v, store.set];
}

// ------------------------------------------------------------------------------- app stores
export type TrackedScheme = { scheme_id: string; slug: string; scheme_name: string };
export type ResultFilters = { categories: string[]; level: "Central" | "State/UT" | null; benefitTypes: string[] };
export type HouseholdSelection = TrackedScheme & { member_id: string };

export const profileStore = createSessionStore<Profile>("ss.profile", {});
export const skippedStore = createSessionStore<string[]>("ss.skipped", []);
export const resultFiltersStore = createSessionStore<ResultFilters>("ss.filters", { categories: [], level: null, benefitTypes: [] });
export const trackedStore = createSessionStore<TrackedScheme[]>("ss.tracked", []);
export const ticksStore = createSessionStore<Record<string, boolean>>("ss.ticks", {});

export const newMemberId = () => `m${Math.random().toString(36).slice(2, 8)}`;
export const householdStore = createSessionStore<Household>("ss.household", {
  shared: {},
  members: [{ member_id: "m1", label: "Me", relation: "self" }],
});
export const householdSkippedStore = createSessionStore<{ attribute: string; member_id: string | null }[]>("ss.hh.skipped", []);
export const householdSelectionsStore = createSessionStore<HouseholdSelection[]>("ss.hh.selections", []);
export const householdTicksStore = createSessionStore<Record<string, boolean>>("ss.hh.ticks", {});

export function toggleTracked(s: TrackedScheme) {
  trackedStore.set((prev) =>
    prev.some((p) => p.scheme_id === s.scheme_id) ? prev.filter((p) => p.scheme_id !== s.scheme_id) : [...prev, s],
  );
}

/** Forget everything this session holds. */
export function clearSession() {
  [profileStore, skippedStore, resultFiltersStore, trackedStore, ticksStore, householdStore, householdSkippedStore,
    householdSelectionsStore, householdTicksStore].forEach((s) => s.reset());
  try { sessionStorage.removeItem("ss.chat"); } catch { /* ignore */ }
}
