import { useSyncExternalStore } from "react";

// Non-sensitive display preferences (theme, language) may persist in localStorage.
export type Theme = "light" | "dark";

const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

function currentTheme(): Theme {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

export function setTheme(t: Theme) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("ss.theme", t); } catch { /* ignore */ }
  emit();
}

export function useTheme(): Theme {
  return useSyncExternalStore(
    (l) => { listeners.add(l); return () => listeners.delete(l); },
    currentTheme,
    () => "light",
  );
}
