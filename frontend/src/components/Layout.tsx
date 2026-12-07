import { ClipboardCheck, Languages, Menu, Moon, Sun, X } from "lucide-react";
import { lazy, Suspense, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import { LANGS, setLanguage, type LangCode } from "../i18n";
import { cx } from "../lib/format";
import { setTheme, useTheme } from "../lib/prefs";
import { trackedStore, useStore } from "../state/store";

const ChatLauncher = lazy(() => import("../features/chat/ChatSheet"));

export function Logo() {
  return (
    <Link to="/" className="flex items-center gap-2 font-display text-xl font-semibold text-ink no-underline hover:no-underline">
      <svg viewBox="0 0 32 32" className="h-8 w-8" aria-hidden>
        <rect width="32" height="32" rx="9" className="fill-brand" />
        <path d="M9 17.5l4.5 4.5L23 11" fill="none" stroke="rgb(var(--marigold))" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      SchemeSense
    </Link>
  );
}

function LanguageSwitcher() {
  const { t, i18n } = useTranslation();
  return (
    <label className="relative inline-flex items-center">
      <Languages aria-hidden className="pointer-events-none absolute left-2.5 h-4 w-4 text-muted" />
      <span className="sr-only">{t("nav.language")}</span>
      <select
        className="h-10 rounded-xl border border-line bg-surface pl-8 pr-2 text-sm"
        value={i18n.language}
        onChange={(e) => void setLanguage(e.target.value as LangCode)}
        data-testid="language-select"
      >
        {LANGS.map((l) => (
          <option key={l.code} value={l.code} lang={l.code}>{l.label}</option>
        ))}
      </select>
    </label>
  );
}

function ThemeToggle() {
  const { t } = useTranslation();
  const theme = useTheme();
  const dark = theme === "dark";
  return (
    <button className="btn-ghost h-10 w-10 p-0" style={{ minHeight: 40 }} onClick={() => setTheme(dark ? "light" : "dark")}
      aria-label={t(dark ? "nav.theme_light" : "nav.theme_dark")} aria-pressed={dark}>
      {dark ? <Sun aria-hidden className="h-4 w-4" /> : <Moon aria-hidden className="h-4 w-4" />}
    </button>
  );
}

function Header() {
  const { t } = useTranslation();
  const [tracked] = useStore(trackedStore);
  const [open, setOpen] = useState(false);
  const loc = useLocation();
  useEffect(() => setOpen(false), [loc.pathname]);
  const links = [
    { to: "/profile", label: t("nav.check") },
    { to: "/results", label: t("nav.results") },
    { to: "/schemes", label: t("nav.browse") },
    { to: "/household", label: t("nav.household") },
    { to: "/about", label: t("nav.about") },
  ];
  const navCls = ({ isActive }: { isActive: boolean }) =>
    cx("rounded-lg px-3 py-2 text-sm font-medium no-underline hover:bg-raised hover:no-underline", isActive ? "text-brand bg-raised" : "text-ink");
  return (
    <header className="sticky top-0 z-40 border-b border-line/70 bg-bg/80 backdrop-blur-md no-print">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 btn-accent">{t("nav.skip")}</a>
      <div className="mx-auto flex h-16 max-w-content items-center gap-3 px-4">
        <Logo />
        <nav aria-label={t("nav.main")} className="ml-4 hidden items-center gap-1 lg:flex">
          {links.map((l) => <NavLink key={l.to} to={l.to} className={navCls}>{l.label}</NavLink>)}
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <Link to="/checklist" className="btn-ghost h-10 px-3" style={{ minHeight: 40 }} data-testid="nav-checklist">
            <ClipboardCheck aria-hidden className="h-4 w-4" />
            <span className="hidden sm:inline">{t("nav.checklist")}</span>
            {tracked.length > 0 && <span className="rounded-full bg-marigold px-1.5 text-xs font-bold text-[#2a1600]">{tracked.length}</span>}
            <span className="sr-only">{t("nav.tracked_count", { count: tracked.length })}</span>
          </Link>
          <div className="hidden sm:block"><LanguageSwitcher /></div>
          <ThemeToggle />
          <button className="btn-ghost h-10 w-10 p-0 lg:hidden" style={{ minHeight: 40 }} aria-expanded={open} aria-controls="mobile-nav"
            aria-label={t(open ? "nav.close_menu" : "nav.open_menu")} onClick={() => setOpen((o) => !o)}>
            {open ? <X aria-hidden className="h-4 w-4" /> : <Menu aria-hidden className="h-4 w-4" />}
          </button>
        </div>
      </div>
      {open && (
        <nav id="mobile-nav" aria-label={t("nav.main")} className="border-t border-line px-4 py-3 lg:hidden">
          <div className="flex flex-col gap-1">
            {links.map((l) => <NavLink key={l.to} to={l.to} className={navCls}>{l.label}</NavLink>)}
            <div className="pt-2 sm:hidden"><LanguageSwitcher /></div>
          </div>
        </nav>
      )}
    </header>
  );
}

function Footer() {
  const { t } = useTranslation();
  return (
    <footer className="mt-16 border-t border-line/70 bg-surface/60 no-print">
      <div className="mx-auto grid max-w-content gap-4 px-4 py-8 text-sm text-muted md:grid-cols-[2fr_1fr]">
        <div className="space-y-2">
          <p>{t("disclaimers.footer")}</p>
          <p>{t("disclaimers.data_short")}</p>
        </div>
        <div className="space-y-2 md:text-right">
          <p><Link to="/about">{t("nav.about_disclaimers")}</Link></p>
          <p className="font-medium text-ink">{t("credits")}</p>
        </div>
      </div>
    </footer>
  );
}

export function Layout() {
  const { pathname } = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return (
    <div className="flex min-h-screen flex-col">
      <Header />
      {/* min-height keeps the footer below the fold while a page chunk loads (no layout shift). */}
      <main id="main" className="mx-auto min-h-[calc(100vh-4rem)] w-full max-w-content flex-1 px-4 py-8" tabIndex={-1}>
        <Outlet />
      </main>
      <Footer />
      <Suspense fallback={null}><ChatLauncher /></Suspense>
    </div>
  );
}
