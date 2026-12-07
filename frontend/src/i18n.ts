import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./locales/en.json";

// All UI strings live in src/locales/*.json. English is bundled; Hindi and Tamil load on demand.
// Text rendered by the API (labels, condition explanations, disclaimers) follows the same language:
// every API request carries ?lang= (api/client.ts). Rules, numbers and scheme text are never
// translated here (rule 14); a machine translation of scheme text is always shown beside the
// official English. The choice is kept in sessionStorage, like the rest of the session.
export const LANGS = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिन्दी" },
  { code: "ta", label: "தமிழ்" },
] as const;
export type LangCode = (typeof LANGS)[number]["code"];

const loaders: Record<string, () => Promise<{ default: Record<string, unknown> }>> = {
  hi: () => import("./locales/hi.json"),
  ta: () => import("./locales/ta.json"),
};

const STORAGE_KEY = "ss.lang";

function savedLang(): LangCode {
  try {
    const l = sessionStorage.getItem(STORAGE_KEY);
    if (l === "hi" || l === "ta" || l === "en") return l;
  } catch { /* ignore */ }
  return "en";
}

export async function setLanguage(code: LangCode) {
  if (code !== "en" && !i18n.hasResourceBundle(code, "translation")) {
    const mod = await loaders[code]();
    i18n.addResourceBundle(code, "translation", mod.default, true, true);
  }
  await i18n.changeLanguage(code);
  document.documentElement.lang = code;
  try { sessionStorage.setItem(STORAGE_KEY, code); } catch { /* ignore */ }
}

/** The active language code ("en" until a translation bundle has loaded). */
export function currentLang(): LangCode {
  const l = i18n.language;
  return l === "hi" || l === "ta" ? l : "en";
}

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en } },
  lng: "en",
  fallbackLng: "en",
  interpolation: { escapeValue: false },
  returnNull: false,
});

const initial = savedLang();
if (initial !== "en") void setLanguage(initial);

export default i18n;
