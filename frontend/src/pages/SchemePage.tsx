import { CalendarClock, Check, ExternalLink, Plus, Wand2 } from "lucide-react";
import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation, useParams, useSearchParams } from "react-router-dom";
import { useExplain, useScheme } from "../api/queries";
import type { ByMode, ChecklistItem, ProfileValue, SchemeDetail, Section } from "../api/types";
import { StatusBadge, VerificationBadge } from "../components/Badges";
import { CardSkeletons, Disclaimer, ErrorNote, SchemeLinks, Skeleton } from "../components/Common";
import { Breakdown } from "../features/breakdown/Breakdown";
import { TranslatedSection } from "../features/translate/TranslatedSection";
import { currentLang } from "../i18n";
import { cx, isSet } from "../lib/format";
import { profileStore, toggleTracked, trackedStore, useStore } from "../state/store";

const WhatIfDrawer = lazy(() => import("../features/whatif/WhatIfDrawer"));
const TABS = ["overview", "eligibility", "benefits", "apply", "documents", "faqs", "sources"] as const;
type Tab = (typeof TABS)[number];

export default function SchemePage() {
  const { slug = "" } = useParams();
  const { t } = useTranslation();
  const { hash } = useLocation();
  const [params, setParams] = useSearchParams();
  const [profile, setProfile] = useStore(profileStore);
  const [tracked] = useStore(trackedStore);
  const detail = useScheme(slug);
  const explain = useExplain(detail.data?.scheme_id, profile);
  const hasProfile = isSet(profile.state as ProfileValue);

  const requested = params.get("tab") as Tab | null;
  const tab: Tab = requested && TABS.includes(requested) ? requested : hash ? "sources" : "eligibility";
  const setTab = (tb: Tab) => { const n = new URLSearchParams(params); n.set("tab", tb); n.delete("whatif"); setParams(n, { replace: true }); };

  // Deep links to a section (#section_id), e.g. from chat citations and condition rows.
  useEffect(() => {
    if (!hash || !detail.data) return;
    const id = decodeURIComponent(hash.slice(1));
    const timer = window.setTimeout(() => {
      const el = document.getElementById(id);
      if (el) { el.scrollIntoView({ block: "center" }); el.focus({ preventScroll: true }); }
    }, 80);
    return () => window.clearTimeout(timer);
  }, [hash, detail.data, tab]);

  if (detail.isError) return <ErrorNote error={detail.error} onRetry={() => detail.refetch()} />;
  if (!detail.data) return <CardSkeletons n={3} />;
  const d = detail.data;
  const isTracked = tracked.some((x) => x.scheme_id === d.scheme_id);
  const whatifOpen = params.get("whatif") === "1";

  const declare = (conditionId: string, answer: boolean | undefined) => {
    const decl = { ...(profile.declarations ?? {}) };
    if (answer === undefined) delete decl[conditionId]; else decl[conditionId] = answer;
    setProfile({ ...profile, declarations: decl });
  };

  return (
    <article>
      <header className="mb-6">
        <nav aria-label={t("common.breadcrumb")} className="mb-3 text-sm text-muted">
          <Link to={hasProfile ? "/results" : "/schemes"}>{t(hasProfile ? "nav.results" : "nav.browse")}</Link> <span aria-hidden>/</span> <span>{d.short_title ?? d.scheme_name}</span>
        </nav>
        <h1 className="text-3xl font-semibold sm:text-4xl">{d.scheme_name}</h1>
        <p className="mt-2 text-sm text-muted">
          {d.state === "Pan India" ? t("common.central") : d.state} · {d.level}{d.department && <> · {d.department}</>}
        </p>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {explain.data && <StatusBadge status={explain.data.scheme.status} />}
          <VerificationBadge status={d.verification_badge.status} />
          {d.categories.map((c) => <span key={c.value} className="chip">{c.display}</span>)}
          {!d.evaluate_for_individual_profile && <span className="chip border-marigold/60">{t("scheme.non_individual")}</span>}
        </div>
        <div className="mt-5 flex flex-wrap gap-2">
          <SchemeLinks applyUrl={d.links.apply_url} officialUrl={d.links.official_info_url} size="md" />
          <button className={isTracked ? "btn-accent" : "btn-ghost"} aria-pressed={isTracked} data-testid="detail-track"
            onClick={() => toggleTracked({ scheme_id: d.scheme_id, slug: d.slug, scheme_name: d.scheme_name })}>
            {isTracked ? <Check aria-hidden className="h-4 w-4" /> : <Plus aria-hidden className="h-4 w-4" />}
            {t(isTracked ? "card.in_checklist" : "card.add_checklist")}
          </button>
          {hasProfile && (
            <button className="btn-ghost" data-testid="detail-whatif"
              onClick={() => { const n = new URLSearchParams(params); n.set("whatif", "1"); setParams(n); }}>
              <Wand2 aria-hidden className="h-4 w-4" />{t("whatif.open")}
            </button>
          )}
        </div>
        {d.deadline_note && <DeadlineNote note={d.deadline_note} />}
      </header>

      <div role="tablist" aria-label={t("scheme.tabs_label")} className="-mx-4 mb-6 flex gap-1 overflow-x-auto border-b border-line px-4">
        {TABS.map((tb, i) => (
          <button key={tb} role="tab" id={`tab-${tb}`} aria-selected={tab === tb} aria-controls="scheme-panel" tabIndex={tab === tb ? 0 : -1}
            onClick={() => setTab(tb)} data-testid={`tab-${tb}`}
            onKeyDown={(e) => {
              if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
              const next = TABS[(i + (e.key === "ArrowRight" ? 1 : TABS.length - 1)) % TABS.length];
              setTab(next); document.getElementById(`tab-${next}`)?.focus();
            }}
            className={cx("whitespace-nowrap border-b-2 px-3 py-3 text-sm font-semibold transition",
              tab === tb ? "border-marigold text-ink" : "border-transparent text-muted hover:text-ink")}>
            {t(`scheme.tab.${tb}`)}
          </button>
        ))}
      </div>

      <div id="scheme-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} tabIndex={-1}>
        {tab === "eligibility" && (
          <>
            {!hasProfile && (
              <Disclaimer tone="warn" className="mb-4">
                {t("scheme.no_profile")} <Link to="/profile">{t("results.go_profile")}</Link>
              </Disclaimer>
            )}
            {explain.isError ? <ErrorNote error={explain.error} onRetry={() => explain.refetch()} />
              : !explain.data ? <div className="space-y-3"><Skeleton className="h-20" /><Skeleton className="h-48" /></div>
              : <div className={cx("transition-opacity", explain.isFetching && "opacity-70")}><Breakdown data={explain.data} slug={d.slug} onDeclare={declare} /></div>}
          </>
        )}
        {tab === "overview" && <Overview d={d} />}
        {tab === "benefits" && <Benefits d={d} />}
        {tab === "apply" && <ApplySteps byMode={d.application.by_mode} modes={d.application.modes} authority={d.application.submission_authority_text} />}
        {tab === "documents" && <Documents items={d.documents.items} />}
        {tab === "faqs" && <Faqs d={d} />}
        {tab === "sources" && <Sources d={d} />}
      </div>

      <Disclaimer className="mt-8">{t("disclaimers.data")}</Disclaimer>

      {whatifOpen && (
        <Suspense fallback={null}>
          <WhatIfDrawer open onClose={() => { const n = new URLSearchParams(params); n.delete("whatif"); setParams(n); }} focusSchemeId={d.scheme_id} />
        </Suspense>
      )}
    </article>
  );
}

function DeadlineNote({ note }: { note: { text: string; url: string | null } }) {
  const { t } = useTranslation();
  return (
    <p className="mt-4 inline-flex items-center gap-2 rounded-xl border border-line bg-raised px-3 py-2 text-sm">
      <CalendarClock aria-hidden className="h-4 w-4 text-teal" />
      {note.url ? <a href={note.url} target="_blank" rel="noopener noreferrer">{t("links.deadline_note")}<span className="sr-only">{t("common.opens_new_tab")}</span></a> : t("links.deadline_note")}
    </p>
  );
}

function Paragraphs({ text }: { text: string | null }) {
  if (!text) return null;
  return <>{text.split(/\n{2,}|\n/).filter(Boolean).map((p, i) => <p key={i} className="mb-3 leading-relaxed">{p}</p>)}</>;
}

function Overview({ d }: { d: SchemeDetail }) {
  const { t } = useTranslation();
  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
      <div className="card p-5 sm:p-6" lang="en">
        {currentLang() !== "en" && (
          <p className="mb-4 rounded-xl border border-line bg-raised/60 p-3 text-sm" lang={currentLang()}>
            {t("translate.overview_note")}{" "}
            <Link to="?tab=sources" replace className="font-semibold underline">{t("translate.overview_link")}</Link>
          </p>
        )}
        {d.overview.brief_description && <p className="mb-4 text-lg">{d.overview.brief_description}</p>}
        <Paragraphs text={d.overview.description} />
        {!d.overview.description && !d.overview.brief_description && <p className="text-muted">{t("scheme.not_in_source")}</p>}
      </div>
      <aside className="space-y-4">
        {d.overview.target_beneficiaries && (
          <div className="card p-5"><h2 className="text-base font-semibold">{t("scheme.beneficiaries")}</h2><p className="mt-2 text-sm">{d.overview.target_beneficiaries}</p></div>
        )}
        {d.tags.length > 0 && (
          <div className="card p-5"><h2 className="text-base font-semibold">{t("scheme.tags")}</h2>
            <div className="mt-2 flex flex-wrap gap-1.5">{d.tags.map((tg) => <span key={tg} className="chip">{tg}</span>)}</div></div>
        )}
        <div className="card p-5 text-sm"><h2 className="text-base font-semibold">{t("verification.title")}</h2><p className="mt-2 text-muted">{d.verification_badge.note}</p></div>
      </aside>
    </div>
  );
}

function Benefits({ d }: { d: SchemeDetail }) {
  const { t } = useTranslation();
  if (!d.benefits.items.length) return <p className="card p-6 text-muted">{t("scheme.not_in_source")}</p>;
  return (
    <div className="space-y-3">
      {!d.benefits.states_rupee_amount && <Disclaimer>{t("scheme.no_amount")}</Disclaimer>}
      <ul className="grid gap-3 md:grid-cols-2">
        {d.benefits.items.map((b) => (
          <li key={b.benefit_id} className="card p-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="chip">{t(`benefit_types.${b.benefit_type}`, { defaultValue: b.benefit_type.replace(/_/g, " ") })}</span>
              {b.amount_text && !b.is_scheme_outlay && <span className="font-semibold">{b.amount_text}</span>}
              {b.frequency && <span className="text-xs text-muted">{b.frequency.replace(/_/g, " ")}</span>}
            </div>
            {b.is_scheme_outlay && <p className="mt-2 text-xs text-unknown">{t("scheme.outlay")}</p>}
            <p className="mt-2 text-sm">{b.benefit_text}</p>
            {b.source_section_id && <p className="mt-2 text-xs"><Link to={`?tab=sources#${b.source_section_id}`}>{t("breakdown.section_link", { id: b.source_section_id })}</Link></p>}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ApplySteps({ byMode, modes, authority }: { byMode: ByMode; modes?: string | null; authority?: string | null }) {
  const { t } = useTranslation();
  const entries = Object.entries(byMode).filter(([, kinds]) => kinds && Object.values(kinds).some((l) => l && l.length));
  if (!entries.length) return <p className="card p-6 text-muted">{t("scheme.no_steps")}</p>;
  return (
    <div className="space-y-4">
      {(modes || authority) && <p className="text-sm text-muted">{[modes, authority].filter(Boolean).join(" · ")}</p>}
      {entries.map(([mode, kinds]) => (
        <section key={mode} className="card p-5">
          <h3 className="text-base font-semibold">{t(`scheme.mode.${mode}`)}</h3>
          {kinds?.description?.map((s) => <p key={s.step_id} className="mt-2 text-sm text-muted">{s.step_text}</p>)}
          {kinds?.step && kinds.step.length > 0 && (
            <ol className="mt-3 space-y-3">
              {kinds.step.map((s) => (
                <li key={s.step_id} className="flex gap-3">
                  <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-brand/10 text-xs font-bold text-brand">{s.step_number}</span>
                  <div className="text-sm">
                    {s.sub_heading && <p className="font-semibold">{s.sub_heading}</p>}
                    <p>{s.step_text}</p>
                    {s.step_detail && <p className="mt-1 text-muted">{s.step_detail}</p>}
                    {s.mentions_date && <p className="mt-1 text-xs text-unknown">{t("links.deadline_note")}</p>}
                  </div>
                </li>
              ))}
            </ol>
          )}
          {(["note", "contact", "tracking"] as const).map((k) => kinds?.[k]?.map((s) => (
            <p key={s.step_id} className="mt-3 rounded-lg bg-raised px-3 py-2 text-sm"><span className="font-semibold">{t(`scheme.entry.${k}`)}: </span>{s.step_text}</p>
          )))}
        </section>
      ))}
    </div>
  );
}

function Documents({ items }: { items: ChecklistItem[] }) {
  const { t } = useTranslation();
  if (!items.length) return <p className="card p-6 text-muted">{t("scheme.no_documents")}</p>;
  return (
    <ul className="grid gap-3 md:grid-cols-2">
      {items.map((it) => (
        <li key={it.checklist_key} className="card p-4">
          <div className="flex items-start justify-between gap-2">
            <p className="font-semibold">{it.display_name}</p>
            <span className={cx("chip", it.requirement_level === "mandatory" && "border-brand/50 text-brand")}>{t(`checklist.level.${it.requirement_level}`)}</span>
          </div>
          {it.applicable_conditions.length > 0 && <p className="mt-2 text-xs text-muted">{t("checklist.when", { what: it.applicable_conditions.join("; ") })}</p>}
          {it.alternatives.length > 0 && <p className="mt-1 text-xs text-muted">{t("checklist.alternatives", { list: it.alternatives.map((a) => a.display_name).join(", ") })}</p>}
        </li>
      ))}
    </ul>
  );
}

function Faqs({ d }: { d: SchemeDetail }) {
  const { t } = useTranslation();
  if (!d.faqs.length) return <p className="card p-6 text-muted">{t("scheme.no_faqs")}</p>;
  return (
    <div className="space-y-2">
      {d.faqs.map((f) => (
        <details key={f.faq_id} className="card group p-4">
          <summary className="cursor-pointer font-semibold">{f.question}</summary>
          <p className="mt-2 text-sm">{f.answer ?? t("scheme.not_in_source")}</p>
        </details>
      ))}
    </div>
  );
}

function Sources({ d }: { d: SchemeDetail }) {
  const { t } = useTranslation();
  const groups = (["official", "application", "guidelines", "help", "other"] as const).filter((g) => d.sources[g].length);
  const sections = useMemo(() => [...d.sections].sort((a, b) => a.section_order - b.section_order), [d.sections]);
  const [requested, setRequested] = useState<Set<string>>(() => new Set());
  const request = (ids: string[]) => setRequested((prev) => new Set([...prev, ...ids]));
  const translating = currentLang() !== "en";
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
      <section aria-labelledby="sections-title" className="space-y-3">
        <h2 id="sections-title" className="section-title">{t("scheme.source_text")}</h2>
        <p className="text-sm text-muted">{t("scheme.source_text_lead")}</p>
        {translating && (
          <div className="card flex flex-wrap items-center justify-between gap-3 p-4">
            <p className="max-w-prose text-sm">{t("translate.lead")}</p>
            <button type="button" className="btn-primary btn-sm" onClick={() => request(sections.map((s) => s.section_id))}
              data-testid="translate-all">{t("translate.show_all")}</button>
          </div>
        )}
        {sections.map((s) => (
          <SectionBlock key={s.section_id} s={s} requested={requested.has(s.section_id)} onRequest={() => request([s.section_id])} />
        ))}
      </section>
      <aside className="space-y-4">
        <h2 className="section-title">{t("scheme.links")}</h2>
        {groups.length === 0 && <p className="text-sm text-muted">{t("scheme.no_links")}</p>}
        {groups.map((g) => (
          <div key={g} className="card p-4">
            <h3 className="text-sm font-semibold">{t(`scheme.source_group.${g}`)}</h3>
            <ul className="mt-2 space-y-2 text-sm">
              {d.sources[g].map((s) => (
                <li key={s.source_id}>
                  <a href={s.source_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-start gap-1.5 break-all">
                    <ExternalLink aria-hidden className="mt-0.5 h-3.5 w-3.5 shrink-0" />{s.source_label || s.source_domain || s.source_url}
                    <span className="sr-only">{t("common.opens_new_tab")}</span>
                  </a>
                  <span className="block text-xs text-muted">{s.type_label}{s.is_official ? ` · ${t("scheme.official_domain")}` : ""}</span>
                </li>
              ))}
            </ul>
          </div>
        ))}
        <p className="text-xs text-muted">{t("scheme.links_note")}</p>
      </aside>
    </div>
  );
}

function SectionBlock({ s, requested, onRequest }: { s: Section; requested: boolean; onRequest: () => void }) {
  const { t } = useTranslation();
  const { hash } = useLocation();
  const target = decodeURIComponent(hash.slice(1)) === s.section_id;
  return (
    <section id={s.section_id} tabIndex={-1} className={cx("card scroll-mt-24 p-4 transition", target && "ring-4 ring-marigold/60")} data-testid="source-section">
      <p className="flex flex-wrap items-center gap-2 text-xs text-muted">
        <span className="chip">{t(`section_type.${s.section_type}`, { defaultValue: s.section_type.replace(/_/g, " ") })}</span>
        {s.section_title && <span className="chip" lang="en">{s.section_title}</span>}
        <code>{s.section_id}</code>
      </p>
      <div className="mt-2"><TranslatedSection s={s} requested={requested} onRequest={onRequest} /></div>
    </section>
  );
}
