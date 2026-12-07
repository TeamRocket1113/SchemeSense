import { Filter, Search, SlidersHorizontal, UserCog, Wand2 } from "lucide-react";
import { lazy, Suspense, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation, useSearchParams } from "react-router-dom";
import { useCategories, useEvaluate, useFollowUp } from "../api/queries";
import type { ProfileValue } from "../api/types";
import { CardSkeletons, Disclaimer, ErrorNote, PageHeader } from "../components/Common";
import { FollowUpCard } from "../features/FollowUpCard";
import { ResultGroups } from "../features/ResultGroups";
import { cx, isSet } from "../lib/format";
import { profileStore, resultFiltersStore, skippedStore, toggleTracked, trackedStore, useStore } from "../state/store";

const WhatIfDrawer = lazy(() => import("../features/whatif/WhatIfDrawer"));

export default function ResultsPage() {
  const { t } = useTranslation();
  const [params, setParams] = useSearchParams();
  const location = useLocation() as { state?: { whatif?: { attribute: string; value: unknown } } };
  const [profile, setProfile] = useStore(profileStore);
  const [skipped, setSkipped] = useStore(skippedStore);
  const [filters, setFilters] = useStore(resultFiltersStore);
  const [tracked] = useStore(trackedStore);
  const [q, setQ] = useState("");
  const [nonIndividual, setNonIndividual] = useState(!!profile.include_non_individual);
  const cats = useCategories();
  const hasState = isSet(profile.state as ProfileValue);

  const apiFilters = useMemo(() => ({
    state: (profile.state as string) ?? null,
    categories: filters.categories,
    level: filters.level,
    include_non_individual: nonIndividual,
  }), [profile.state, filters.categories, filters.level, nonIndividual]);
  const result = useEvaluate(profile, apiFilters, hasState);
  const followUp = useFollowUp(profile, skipped, hasState);
  const benefitTypes = useMemo(() => {
    const all = new Set<string>();
    if (result.data) for (const g of [result.data.likely_eligible, result.data.possibly_eligible, result.data.not_eligible]) g.forEach((c) => c.benefit_types.forEach((b) => all.add(b)));
    return Array.from(all).sort();
  }, [result.data]);

  const whatifOpen = params.get("whatif") === "1";
  const setWhatif = (open: boolean) => {
    const next = new URLSearchParams(params);
    if (open) next.set("whatif", "1"); else next.delete("whatif");
    setParams(next, { replace: false, state: location.state });
  };

  if (!hasState) {
    return (
      <div className="mx-auto max-w-xl text-center">
        <PageHeader title={t("results.title")} />
        <div className="card p-8">
          <p className="text-muted">{t("results.need_state")}</p>
          <Link to="/profile" className="btn-primary mt-5">{t("results.go_profile")}</Link>
        </div>
      </div>
    );
  }

  const toggleList = (list: string[], v: string) => (list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  const activeFilterCount = filters.categories.length + (filters.level ? 1 : 0) + filters.benefitTypes.length;

  return (
    <div>
      <PageHeader
        title={t("results.title")}
        lead={result.data ? t("results.lead", { count: result.data.evaluated_count, state: profile.state as string }) : undefined}
      >
        <Link to="/profile" className="btn-ghost"><UserCog aria-hidden className="h-4 w-4" />{t("results.edit_profile")}</Link>
        <button className="btn-accent" onClick={() => setWhatif(true)} data-testid="open-whatif">
          <Wand2 aria-hidden className="h-4 w-4" />{t("whatif.open")}
        </button>
      </PageHeader>

      <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
        <div className="min-w-0 space-y-5">
          <div className="glass flex flex-wrap items-center gap-3 p-3">
            <label className="relative min-w-[12rem] flex-1">
              <span className="sr-only">{t("results.search")}</span>
              <Search aria-hidden className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
              <input className="input pl-9" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("results.search")} data-testid="results-search" />
            </label>
            <details className="group relative">
              <summary className="btn-ghost cursor-pointer list-none">
                <Filter aria-hidden className="h-4 w-4" />{t("results.filters")}
                {activeFilterCount > 0 && <span className="rounded-full bg-brand px-1.5 text-xs text-on-brand">{activeFilterCount}</span>}
              </summary>
              <div className="absolute right-0 z-30 mt-2 w-[min(22rem,85vw)] space-y-4 rounded-2xl border border-line bg-surface p-4 shadow-2xl">
                <fieldset>
                  <legend className="label">{t("results.level")}</legend>
                  <div className="flex flex-wrap gap-2">
                    {[null, "Central", "State/UT"].map((l) => (
                      <button key={l ?? "all"} type="button" aria-pressed={filters.level === l}
                        className={cx("chip px-3 py-1.5", filters.level === l && "border-brand bg-brand text-on-brand")}
                        onClick={() => setFilters({ ...filters, level: l as typeof filters.level })}>
                        {l === null ? t("results.level_all") : l === "Central" ? t("common.central") : t("results.level_state")}
                      </button>
                    ))}
                  </div>
                </fieldset>
                <fieldset>
                  <legend className="label">{t("results.category")}</legend>
                  <div className="flex max-h-48 flex-wrap gap-2 overflow-y-auto">
                    {cats.data?.map((c) => (
                      <button key={c.value} type="button" aria-pressed={filters.categories.includes(c.value)}
                        className={cx("chip px-3 py-1.5", filters.categories.includes(c.value) && "border-brand bg-brand text-on-brand")}
                        onClick={() => setFilters({ ...filters, categories: toggleList(filters.categories, c.value) })}>
                        {c.display}
                      </button>
                    ))}
                  </div>
                </fieldset>
                <fieldset>
                  <legend className="label">{t("results.benefit_type")}</legend>
                  <div className="flex flex-wrap gap-2">
                    {benefitTypes.map((b) => (
                      <button key={b} type="button" aria-pressed={filters.benefitTypes.includes(b)}
                        className={cx("chip px-3 py-1.5", filters.benefitTypes.includes(b) && "border-brand bg-brand text-on-brand")}
                        onClick={() => setFilters({ ...filters, benefitTypes: toggleList(filters.benefitTypes, b) })}>
                        {t(`benefit_types.${b}`, { defaultValue: b.replace(/_/g, " ") })}
                      </button>
                    ))}
                  </div>
                </fieldset>
                {activeFilterCount > 0 && (
                  <button className="btn-ghost btn-sm" onClick={() => setFilters({ categories: [], level: null, benefitTypes: [] })}>{t("results.clear_filters")}</button>
                )}
              </div>
            </details>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="h-4 w-4 accent-[rgb(var(--brand))]" checked={nonIndividual}
                onChange={(e) => { setNonIndividual(e.target.checked); setProfile({ ...profile, include_non_individual: e.target.checked || undefined }); }}
                data-testid="toggle-non-individual" />
              <SlidersHorizontal aria-hidden className="h-4 w-4 text-muted" />
              {t("results.show_non_individual")}
            </label>
          </div>

          {result.isError ? (
            <ErrorNote error={result.error} onRetry={() => result.refetch()} />
          ) : !result.data ? (
            <CardSkeletons n={4} />
          ) : (
            <div className={cx("transition-opacity", result.isFetching && "opacity-60")} aria-busy={result.isFetching}>
              <ResultGroups
                data={result.data} q={q} benefitTypes={filters.benefitTypes}
                isTracked={(s) => tracked.some((x) => x.scheme_id === s.scheme_id)}
                onToggle={(s) => toggleTracked({ scheme_id: s.scheme_id, slug: s.slug, scheme_name: s.scheme_name })}
              />
              {result.data.not_applicable_count > 0 && (
                <p className="mt-4 text-sm text-muted">{t("results.not_applicable", { count: result.data.not_applicable_count })}</p>
              )}
            </div>
          )}
        </div>

        <aside className="space-y-4 lg:sticky lg:top-24 lg:self-start">
          <FollowUpCard
            question={followUp.data?.question} loading={followUp.isFetching} done={!!followUp.data?.done}
            possiblyCount={followUp.data?.possibly_eligible_count}
            onAnswer={(a, v) => setProfile({ ...profile, [a]: v })}
            onSkip={(a) => setSkipped([...skipped, a])}
          />
          {tracked.length > 0 && (
            <Link to="/checklist" className="btn-primary w-full" data-testid="go-checklist">{t("results.go_checklist", { count: tracked.length })}</Link>
          )}
          <Disclaimer>{t("disclaimers.results")}</Disclaimer>
          <Disclaimer>{t("disclaimers.data")}</Disclaimer>
        </aside>
      </div>

      {whatifOpen && (
        <Suspense fallback={null}>
          <WhatIfDrawer open={whatifOpen} onClose={() => setWhatif(false)} initial={location.state?.whatif} />
        </Suspense>
      )}
    </div>
  );
}
