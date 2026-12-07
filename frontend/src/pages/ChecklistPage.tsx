import { useQuery } from "@tanstack/react-query";
import { Printer, X } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { CardSkeletons, Disclaimer, ErrorNote, PageHeader, Skeleton } from "../components/Common";
import { ChecklistView } from "../features/checklist/ChecklistView";
import { UnlocksPanel } from "../features/checklist/UnlocksPanel";
import { ScholarshipPanel } from "../features/scholarships/ScholarshipPanel";
import { ticksStore, toggleTracked, trackedStore, useStore } from "../state/store";

const GraphPanel = lazy(() => import("../features/graph/GraphPanel"));

export default function ChecklistPage() {
  const { t } = useTranslation();
  const [tracked] = useStore(trackedStore);
  const [ticks, setTicks] = useStore(ticksStore);
  const [hoverKey, setHoverKey] = useState<string | null>(null);
  const ids = tracked.map((s) => s.scheme_id);
  const q = useQuery({ queryKey: ["checklist", ids], queryFn: () => api.checklist(ids), enabled: ids.length > 0 });

  return (
    <div>
      <PageHeader title={t("checklist.title")} lead={t("checklist.lead")}>
        {ids.length > 0 && <button className="btn-ghost no-print" onClick={() => window.print()} data-testid="print"><Printer aria-hidden className="h-4 w-4" />{t("checklist.print")}</button>}
      </PageHeader>

      {ids.length === 0 ? (
        <div className="card mx-auto max-w-xl p-8 text-center">
          <p className="text-muted">{t("checklist.empty")}</p>
          <Link to="/results" className="btn-primary mt-5">{t("checklist.go_results")}</Link>
        </div>
      ) : (
        <div className="space-y-6">
          <section aria-labelledby="tracked-title" className="card p-4">
            <h2 id="tracked-title" className="text-sm font-semibold">{t("checklist.tracked", { count: tracked.length })}</h2>
            <ul className="mt-2 flex flex-wrap gap-2">
              {tracked.map((s) => (
                <li key={s.scheme_id} className="chip py-1 pl-3 pr-1">
                  <Link to={`/schemes/${s.slug}`} className="text-ink">{s.scheme_name}</Link>
                  <button className="no-print ml-1 rounded-full p-1 hover:bg-surface" onClick={() => toggleTracked(s)} aria-label={t("checklist.remove", { name: s.scheme_name })}>
                    <X aria-hidden className="h-3 w-3" />
                  </button>
                </li>
              ))}
            </ul>
          </section>

          <ScholarshipPanel schemeIds={ids} />

          <div className="grid gap-6 xl:grid-cols-[1fr_24rem]">
            <div className="min-w-0">
              {q.isError ? <ErrorNote error={q.error} onRetry={() => q.refetch()} />
                : !q.data ? <CardSkeletons n={4} />
                : (
                  <ChecklistView
                    data={q.data} ticks={ticks}
                    onTick={(k, v) => setTicks({ ...ticks, [k]: v })}
                    chips={(it) => it.required_by.map((r) => (
                      <Link key={r.scheme_id} to={`/schemes/${r.slug}?tab=documents`} className="chip no-underline hover:border-brand" data-testid="needed-by">
                        {r.scheme_name}{r.requirement_type !== it.requirement_level && <span className="text-muted">· {t(`checklist.level.${r.requirement_type}`)}</span>}
                      </Link>
                    ))}
                  />
                )}
            </div>
            <aside className="space-y-6 no-print">
              <UnlocksPanel schemeIds={ids} onHover={setHoverKey} />
            </aside>
          </div>

          <div className="no-print">
            <Suspense fallback={<Skeleton className="h-96" />}><GraphPanel schemeIds={ids} highlightKey={hoverKey} /></Suspense>
          </div>

          <Disclaimer>{t("disclaimers.privacy")}</Disclaimer>
          <Disclaimer>{t("disclaimers.data")}</Disclaimer>
        </div>
      )}
    </div>
  );
}
