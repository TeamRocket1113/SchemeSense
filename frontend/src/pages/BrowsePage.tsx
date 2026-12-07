import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { useCategories } from "../api/queries";
import { CardSkeletons, ErrorNote, PageHeader, SchemeLinks } from "../components/Common";
import { listStagger, rise } from "../lib/motion";

/** Browse and hybrid search (no profile involved; the query text is not personal data). */
export default function BrowsePage() {
  const { t, i18n } = useTranslation();
  const [params, setParams] = useSearchParams();
  const [text, setText] = useState(params.get("q") ?? "");
  useEffect(() => setText(params.get("q") ?? ""), [params]);
  const q = params.get("q") ?? "";
  const state = params.get("state") ?? "";
  const category = params.get("category") ?? "";
  const allStates = params.get("all_states") === "1";   // turn off scoping to a state the query names
  const page = Number(params.get("page") ?? "1");
  const cats = useCategories();
  const states = useQuery({ queryKey: ["states"], queryFn: api.states, staleTime: Infinity });

  const set = (k: string, v: string) => {
    const n = new URLSearchParams(params);
    if (v) n.set(k, v); else n.delete(k);
    if (k !== "page") n.delete("page");
    setParams(n);
  };

  const search = useQuery({
    queryKey: ["search", q, state, category, allStates, i18n.language],
    queryFn: () => {
      const p = new URLSearchParams({ q, lang: ["en", "hi", "ta"].includes(i18n.language) ? i18n.language : "en", k: "20" });
      if (state) { p.set("state", state); if (state !== "Pan India") p.set("include_central", "true"); }
      if (category) p.append("category", category);
      if (allStates) p.set("scope_from_query", "false");
      return api.search(p);
    },
    enabled: !!q,
    placeholderData: keepPreviousData,
  });
  const list = useQuery({
    queryKey: ["schemes", state, category, page],
    queryFn: () => {
      const p = new URLSearchParams({ page: String(page), page_size: "20" });
      if (state) { p.set("state", state); if (state !== "Pan India") p.set("include_central", "true"); }
      if (category) p.append("category", category);
      return api.schemes(p);
    },
    enabled: !q,
    placeholderData: keepPreviousData,
  });

  return (
    <div>
      <PageHeader title={t("browse.title")} lead={t("browse.lead")} />
      <form className="glass flex flex-wrap gap-3 p-3" role="search" onSubmit={(e) => { e.preventDefault(); set("q", text.trim()); }}>
        <label className="relative min-w-[14rem] flex-[2]">
          <span className="sr-only">{t("browse.search")}</span>
          <Search aria-hidden className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
          <input className="input pl-9" type="search" value={text} onChange={(e) => setText(e.target.value)} placeholder={t("browse.search_placeholder")} data-testid="browse-search" />
        </label>
        <label className="min-w-[10rem] flex-1">
          <span className="sr-only">{t("browse.state")}</span>
          <select className="input" value={state} onChange={(e) => set("state", e.target.value)}>
            <option value="">{t("browse.all_states")}</option>
            {states.data?.map((s) => <option key={s.value} value={s.value}>{s.display} ({s.count})</option>)}
          </select>
        </label>
        <label className="min-w-[10rem] flex-1">
          <span className="sr-only">{t("results.category")}</span>
          <select className="input" value={category} onChange={(e) => set("category", e.target.value)}>
            <option value="">{t("browse.all_categories")}</option>
            {cats.data?.map((c) => <option key={c.value} value={c.value}>{c.display} ({c.count})</option>)}
          </select>
        </label>
        <button className="btn-primary" type="submit">{t("browse.search")}</button>
      </form>

      <div className="mt-6">
        {q ? (
          search.isError ? <ErrorNote error={search.error} onRetry={() => search.refetch()} />
            : !search.data ? <CardSkeletons n={4} />
            : (
              <>
                <p className="mb-3 text-xs text-muted">{t(search.data.mode === "hybrid" ? "browse.mode_hybrid" : "browse.mode_keyword")}</p>
                {search.data.state_from_query && (
                  <p className="mb-3 flex flex-wrap items-center gap-2 text-sm text-ink" data-testid="state-from-query">
                    {t("browse.state_from_query", { state: states.data?.find((s) => s.value === search.data.state_from_query)?.display ?? search.data.state_from_query })}
                    <button type="button" className="btn-ghost text-sm" onClick={() => set("all_states", "1")}>{t("browse.search_all_states")}</button>
                  </p>
                )}
                {search.data.items.length === 0 && <p className="card p-6 text-center text-muted">{t("results.empty")}</p>}
                <motion.ul initial="hidden" animate="show" variants={listStagger} className="grid gap-3 md:grid-cols-2" key={q}>
                  {search.data.items.map((it) => (
                    <motion.li key={it.scheme_id} variants={rise} className="card p-4">
                      <h2 className="font-sans text-base font-semibold"><Link to={`/schemes/${it.slug}`} className="text-ink">{it.scheme_name}</Link></h2>
                      <p className="mt-1 text-xs text-muted">{it.state === "Pan India" ? t("common.central") : it.state} · {it.categories.slice(0, 2).join(", ")}</p>
                      {it.sections.slice(0, 2).map((s) => (
                        <Link key={s.section_id} to={`/schemes/${it.slug}?tab=sources#${s.section_id}`} className="mt-2 block rounded-lg bg-raised/60 p-2 text-xs text-ink no-underline hover:bg-raised">
                          {/* snippet_html is HTML-escaped by the backend; only <mark> is added. */}
                          <span className="[&_mark]:rounded [&_mark]:bg-marigold/40 [&_mark]:px-0.5 [&_mark]:text-ink" dangerouslySetInnerHTML={{ __html: s.snippet_html }} />
                        </Link>
                      ))}
                      <div className="mt-3 flex flex-wrap gap-2">
                        <SchemeLinks applyUrl={it.primary_action?.kind === "apply" ? it.primary_action.url : null} officialUrl={it.primary_action?.kind === "official" ? it.primary_action.url : null} />
                      </div>
                    </motion.li>
                  ))}
                </motion.ul>
              </>
            )
        ) : list.isError ? <ErrorNote error={list.error} onRetry={() => list.refetch()} />
          : !list.data ? <CardSkeletons n={4} />
          : (
            <>
              <p className="mb-3 text-sm text-muted">{t("browse.total", { count: list.data.total })}</p>
              <motion.ul initial="hidden" animate="show" variants={listStagger} className="grid gap-3 md:grid-cols-2" key={`${state}${category}${page}`}>
                {list.data.items.map((s) => (
                  <motion.li key={s.scheme_id} variants={rise} className="card flex flex-col p-4">
                    <h2 className="font-sans text-base font-semibold"><Link to={`/schemes/${s.slug}`} className="text-ink">{s.scheme_name}</Link></h2>
                    <p className="mt-1 text-xs text-muted">{s.state === "Pan India" ? t("common.central") : s.state} · {s.categories.slice(0, 2).join(", ")}</p>
                    {s.brief_description && <p className="mt-2 line-clamp-3 text-sm">{s.brief_description}</p>}
                    <div className="mt-auto flex flex-wrap gap-2 pt-3"><SchemeLinks applyUrl={s.apply_url} officialUrl={s.official_info_url} /></div>
                  </motion.li>
                ))}
              </motion.ul>
              <nav className="mt-6 flex items-center justify-center gap-3" aria-label={t("browse.pagination")}>
                <button className="btn-ghost" disabled={page <= 1} onClick={() => set("page", String(page - 1))}>{t("browse.prev")}</button>
                <span className="text-sm text-muted">{t("browse.page", { page, pages: Math.max(1, Math.ceil(list.data.total / 20)) })}</span>
                <button className="btn-ghost" disabled={page * 20 >= list.data.total} onClick={() => set("page", String(page + 1))}>{t("browse.next")}</button>
              </nav>
            </>
          )}
      </div>
    </div>
  );
}
