import { useQuery } from "@tanstack/react-query";
import { Printer, UserRound } from "lucide-react";
import { lazy, Suspense } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { CardSkeletons, Disclaimer, ErrorNote, PageHeader, Skeleton } from "../components/Common";
import { ChecklistView } from "../features/checklist/ChecklistView";
import { UnlocksPanel } from "../features/checklist/UnlocksPanel";
import { ScholarshipPanel } from "../features/scholarships/ScholarshipPanel";
import { householdSelectionsStore, householdStore, householdTicksStore, useStore } from "../state/store";

const GraphPanel = lazy(() => import("../features/graph/GraphPanel"));

export default function HouseholdChecklistPage() {
  const { t } = useTranslation();
  const [hh] = useStore(householdStore);
  const [selections] = useStore(householdSelectionsStore);
  const [ticks, setTicks] = useStore(householdTicksStore);
  const memberLabel = (id: string) => hh.members.find((m) => m.member_id === id)?.label ?? id;
  const pairs = selections.filter((s) => hh.members.some((m) => m.member_id === s.member_id));
  const schemeIds = Array.from(new Set(pairs.map((s) => s.scheme_id)));
  const q = useQuery({
    queryKey: ["household-checklist", pairs.map((s) => `${s.member_id}:${s.scheme_id}`)],
    queryFn: () => api.householdChecklist(pairs.map(({ member_id, scheme_id }) => ({ member_id, scheme_id }))),
    enabled: pairs.length > 0,
  });

  return (
    <div>
      <PageHeader title={t("household.checklist_title")} lead={t("household.checklist_lead")}>
        <Link to="/household/results" className="btn-ghost">{t("household.back_results")}</Link>
        {pairs.length > 0 && <button className="btn-ghost" onClick={() => window.print()}><Printer aria-hidden className="h-4 w-4" />{t("checklist.print")}</button>}
      </PageHeader>
      {pairs.length === 0 ? (
        <div className="card mx-auto max-w-xl p-8 text-center">
          <p className="text-muted">{t("household.checklist_empty")}</p>
          <Link to="/household/results" className="btn-primary mt-5">{t("household.back_results")}</Link>
        </div>
      ) : (
        <div className="space-y-6">
          <ScholarshipPanel schemeIds={schemeIds} />
          <div className="grid gap-6 xl:grid-cols-[1fr_24rem]">
            <div className="min-w-0">
              {q.isError ? <ErrorNote error={q.error} onRetry={() => q.refetch()} />
                : !q.data ? <CardSkeletons n={4} />
                : (
                  <ChecklistView
                    data={q.data} ticks={ticks} onTick={(k, v) => setTicks({ ...ticks, [k]: v })}
                    chips={(it) => (it.needed_by ?? []).map((n) => (
                      <span key={`${n.member_id}:${n.scheme_id}`} className="chip" data-testid="member-scheme-chip">
                        <UserRound aria-hidden className="h-3 w-3 text-teal" />
                        <span className="font-semibold">{memberLabel(n.member_id)}</span>
                        <span className="text-muted">· {n.scheme_name}</span>
                      </span>
                    ))}
                  />
                )}
            </div>
            <aside className="no-print"><UnlocksPanel schemeIds={schemeIds} /></aside>
          </div>
          <div className="no-print"><Suspense fallback={<Skeleton className="h-96" />}><GraphPanel schemeIds={schemeIds} /></Suspense></div>
          <Disclaimer>{t("disclaimers.household")}</Disclaimer>
          <Disclaimer>{t("disclaimers.privacy")}</Disclaimer>
        </div>
      )}
    </div>
  );
}
