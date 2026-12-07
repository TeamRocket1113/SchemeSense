import { useQuery } from "@tanstack/react-query";
import { KeyRound } from "lucide-react";
import { useTranslation } from "react-i18next";
import { api } from "../../api/client";
import { Skeleton } from "../../components/Common";

/** E3: "Getting this certificate unlocks N of your schemes" (counts from the graph API). */
export function UnlocksPanel({ schemeIds, onHover }: { schemeIds: string[]; onHover?: (key: string | null) => void }) {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["unlocks", schemeIds], queryFn: () => api.unlocks(schemeIds), enabled: schemeIds.length > 0 });
  return (
    <section className="card p-5" aria-labelledby="unlocks-title" data-testid="unlocks">
      <h2 id="unlocks-title" className="flex items-center gap-2 text-lg font-semibold"><KeyRound aria-hidden className="h-5 w-5 text-marigold-ink" />{t("unlocks.title")}</h2>
      <p className="mt-1 text-sm text-muted">{t("unlocks.lead", { count: q.data?.scheme_count ?? schemeIds.length })}</p>
      {q.isLoading && <div className="mt-3 space-y-2"><Skeleton className="h-10" /><Skeleton className="h-10" /></div>}
      <ol className="mt-3 space-y-2">
        {q.data?.items.slice(0, 8).map((it, i) => (
          <li key={it.checklist_key} className="rounded-xl border border-line p-3"
            onMouseEnter={() => onHover?.(it.checklist_key)} onMouseLeave={() => onHover?.(null)}
            onFocus={() => onHover?.(it.checklist_key)} onBlur={() => onHover?.(null)} tabIndex={0} data-testid="unlock-item">
            <div className="flex items-center gap-3">
              <span className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-brand/10 text-xs font-bold text-brand">{i + 1}</span>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold">{it.display_name}</p>
                <p className="text-xs text-muted">{t("unlocks.item", { count: it.unlocks_count })}</p>
              </div>
              <span className="text-lg font-bold tabular-nums text-teal" aria-hidden>{it.unlocks_count}</span>
            </div>
            {it.evidences.length > 0 && (
              <p className="mt-2 text-xs text-muted">{t("unlocks.evidences", { list: it.evidences.map((e) => e.label).join(", ") })}</p>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
