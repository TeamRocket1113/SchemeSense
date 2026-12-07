import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { CheckCircle2, ClipboardList, HelpCircle, Pencil, Search } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api, cleanProfile } from "../api/client";
import type { HouseholdEvaluateResponse, ProfileValue } from "../api/types";
import { CardSkeletons, Disclaimer, ErrorNote, PageHeader } from "../components/Common";
import { FollowUpCard } from "../features/FollowUpCard";
import { ResultGroups } from "../features/ResultGroups";
import { cx, isSet } from "../lib/format";
import { listStagger, rise } from "../lib/motion";
import {
  householdSelectionsStore, householdSkippedStore, householdStore, useStore, type HouseholdSelection,
} from "../state/store";

export default function HouseholdResultsPage() {
  const { t } = useTranslation();
  const [hh, setHh] = useStore(householdStore);
  const [skipped, setSkipped] = useStore(householdSkippedStore);
  const [selections, setSelections] = useStore(householdSelectionsStore);
  const [tab, setTab] = useState<string>("combined");
  const [q, setQ] = useState("");
  const ready = isSet(hh.shared.state as ProfileValue);
  const res = useQuery({
    queryKey: ["household", cleanProfile(hh.shared), hh.members.map((m) => cleanProfile(m)), skipped],
    queryFn: () => api.householdEvaluate(hh, skipped),
    enabled: ready,
    placeholderData: keepPreviousData,
  });

  if (!ready) {
    return (
      <div className="card mx-auto max-w-xl p-8 text-center">
        <p className="text-muted">{t("household.state_required")}</p>
        <Link to="/household" className="btn-primary mt-5">{t("household.edit")}</Link>
      </div>
    );
  }
  if (res.isError) return <ErrorNote error={res.error} onRetry={() => res.refetch()} />;
  if (!res.data) return <CardSkeletons n={4} />;
  const d = res.data;

  const isSelected = (member_id: string, scheme_id: string) => selections.some((s) => s.member_id === member_id && s.scheme_id === scheme_id);
  const toggleSel = (s: HouseholdSelection) =>
    setSelections(isSelected(s.member_id, s.scheme_id)
      ? selections.filter((x) => !(x.member_id === s.member_id && x.scheme_id === s.scheme_id))
      : [...selections, s]);
  const slugOf = (schemeId: string) => {
    for (const m of d.members) for (const g of [m.results.likely_eligible, m.results.possibly_eligible, m.results.not_eligible]) {
      const c = g.find((x) => x.scheme_id === schemeId);
      if (c) return c.slug;
    }
    return schemeId;
  };

  const answer = (attribute: string, value: ProfileValue) => {
    const qn = d.follow_up.question;
    if (!qn) return;
    if (qn.level === "shared") setHh({ ...hh, shared: { ...hh.shared, [attribute]: value } });
    else setHh({ ...hh, members: hh.members.map((m) => (m.member_id === qn.member_id ? { ...m, [attribute]: value } : m)) });
  };
  const skip = (attribute: string) => setSkipped([...skipped, { attribute, member_id: d.follow_up.question?.level === "shared" ? null : d.follow_up.question?.member_id ?? null }]);

  return (
    <div>
      <PageHeader title={t("household.results_title")} lead={t("household.results_lead", { count: d.members.length })}>
        <Link to="/household" className="btn-ghost"><Pencil aria-hidden className="h-4 w-4" />{t("household.edit")}</Link>
        <Link to="/household/checklist" className="btn-primary" data-testid="go-household-checklist">
          <ClipboardList aria-hidden className="h-4 w-4" />{t("household.checklist_cta", { count: selections.length })}
        </Link>
      </PageHeader>

      <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
        <div className="min-w-0">
          <div role="tablist" aria-label={t("household.tabs_label")} className="-mx-4 mb-5 flex gap-1 overflow-x-auto border-b border-line px-4">
            {[{ id: "combined", label: t("household.combined") }, ...d.members.map((m) => ({ id: m.member_id, label: m.label }))].map((tb) => (
              <button key={tb.id} role="tab" aria-selected={tab === tb.id} onClick={() => setTab(tb.id)} data-testid={`hh-tab-${tb.id}`}
                className={cx("whitespace-nowrap border-b-2 px-3 py-3 text-sm font-semibold", tab === tb.id ? "border-marigold text-ink" : "border-transparent text-muted hover:text-ink")}>
                {tb.label}
              </button>
            ))}
          </div>

          {tab === "combined" ? (
            <Matrix d={d} isSelected={isSelected} toggle={(mid, sid, name) => toggleSel({ member_id: mid, scheme_id: sid, scheme_name: name, slug: slugOf(sid) })} slugOf={slugOf} />
          ) : (
            (() => {
              const m = d.members.find((x) => x.member_id === tab);
              if (!m) return null;
              return (
                <div role="tabpanel">
                  <label className="relative mb-4 block max-w-sm">
                    <span className="sr-only">{t("results.search")}</span>
                    <Search aria-hidden className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
                    <input className="input pl-9" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("results.search")} />
                  </label>
                  {m.overridden_shared.length > 0 && <p className="mb-3 text-xs text-muted">{t("household.overridden", { list: m.overridden_shared.join(", ") })}</p>}
                  <ResultGroups
                    key={m.member_id} idPrefix={`hh-${m.member_id}`} data={m.results} q={q} benefitTypes={[]}
                    isTracked={(s) => isSelected(m.member_id, s.scheme_id)}
                    onToggle={(s) => toggleSel({ member_id: m.member_id, scheme_id: s.scheme_id, scheme_name: s.scheme_name, slug: s.slug })}
                    trackLabel={[t("household.add_for", { name: m.label }), t("household.added_for", { name: m.label })]}
                  />
                </div>
              );
            })()
          )}
        </div>

        <aside className="space-y-4 lg:sticky lg:top-24 lg:self-start">
          <FollowUpCard
            testId="household-follow-up"
            question={d.follow_up.question} loading={res.isFetching} done={d.follow_up.done}
            possiblyCount={d.follow_up.possibly_eligible_pairs}
            subject={d.follow_up.question ? (d.follow_up.question.level === "shared" ? t("household.whole_household") : d.follow_up.question.member_label ?? undefined) : undefined}
            onAnswer={answer} onSkip={skip}
          />
          <Disclaimer>{t("disclaimers.household")}</Disclaimer>
          <Disclaimer>{t("disclaimers.results")}</Disclaimer>
        </aside>
      </div>
    </div>
  );
}

function Matrix({ d, isSelected, toggle, slugOf }: {
  d: HouseholdEvaluateResponse;
  isSelected: (m: string, s: string) => boolean;
  toggle: (memberId: string, schemeId: string, name: string) => void;
  slugOf: (schemeId: string) => string;
}) {
  const { t } = useTranslation();
  const [limit, setLimit] = useState(30);
  if (!d.combined.length) return <p className="card p-6 text-muted">{t("household.no_combined")}</p>;
  return (
    <section aria-labelledby="matrix-title">
      <h2 id="matrix-title" className="section-title">{t("household.matrix_title")}</h2>
      <p className="mb-4 text-sm text-muted">{t("household.matrix_lead")}</p>
      <div className="overflow-x-auto rounded-2xl border border-line bg-surface">
        <table className="w-full min-w-[36rem] text-sm" data-testid="household-matrix">
          <caption className="sr-only">{t("household.matrix_title")}</caption>
          <thead className="bg-raised text-left text-xs uppercase tracking-wide text-muted">
            <tr>
              <th scope="col" className="sticky left-0 bg-raised px-3 py-2">{t("household.scheme")}</th>
              {d.members.map((m) => <th key={m.member_id} scope="col" className="px-3 py-2 text-center">{m.label}</th>)}
            </tr>
          </thead>
          <motion.tbody initial="hidden" animate="show" variants={listStagger}>
            {d.combined.slice(0, limit).map((c) => (
              <motion.tr key={c.scheme_id} variants={rise} className="border-t border-line" data-testid="matrix-row">
                <th scope="row" className="sticky left-0 max-w-[18rem] bg-surface px-3 py-2 text-left font-medium">
                  <Link to={`/schemes/${slugOf(c.scheme_id)}?tab=eligibility`} className="text-ink">{c.scheme_name}</Link>
                </th>
                {d.members.map((m) => {
                  const likely = c.likely_eligible.some((x) => x.member_id === m.member_id);
                  const possibly = c.possibly_eligible.some((x) => x.member_id === m.member_id);
                  const sel = isSelected(m.member_id, c.scheme_id);
                  return (
                    <td key={m.member_id} className="px-3 py-2 text-center">
                      {likely || possibly ? (
                        <div className="flex flex-col items-center gap-1">
                          <span className={cx("inline-flex items-center gap-1 text-xs font-semibold", likely ? "text-pass" : "text-unknown")}>
                            {likely ? <CheckCircle2 aria-hidden className="h-4 w-4" /> : <HelpCircle aria-hidden className="h-4 w-4" />}
                            {t(likely ? "status.likely_short" : "status.possibly_short")}
                          </span>
                          <label className="inline-flex items-center gap-1 text-[11px] text-muted">
                            <input type="checkbox" className="h-3.5 w-3.5 accent-[rgb(var(--brand))]" checked={sel}
                              onChange={() => toggle(m.member_id, c.scheme_id, c.scheme_name)} data-testid="matrix-select" />
                            {t("household.select")}<span className="sr-only">: {c.scheme_name}, {m.label}</span>
                          </label>
                        </div>
                      ) : (
                        <span className="text-muted"><span aria-hidden>—</span><span className="sr-only">{t("household.cell_none")}</span></span>
                      )}
                    </td>
                  );
                })}
              </motion.tr>
            ))}
          </motion.tbody>
        </table>
      </div>
      {d.combined.length > limit && <button className="btn-ghost mt-4" onClick={() => setLimit((l) => l + 30)}>{t("results.show_more", { count: Math.min(30, d.combined.length - limit), remaining: d.combined.length - limit })}</button>}
    </section>
  );
}
