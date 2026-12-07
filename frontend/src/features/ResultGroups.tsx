import { motion } from "framer-motion";
import { CheckCircle2, HelpCircle, XCircle } from "lucide-react";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import type { EvaluateResponse, SchemeCard } from "../api/types";
import { cx } from "../lib/format";
import { listStagger } from "../lib/motion";
import { SchemeCardView } from "./SchemeCardView";

export type GroupKey = "likely_eligible" | "possibly_eligible" | "not_eligible";
const GROUPS: { key: GroupKey; icon: typeof CheckCircle2; cls: string }[] = [
  { key: "likely_eligible", icon: CheckCircle2, cls: "text-pass" },
  { key: "possibly_eligible", icon: HelpCircle, cls: "text-unknown" },
  { key: "not_eligible", icon: XCircle, cls: "text-fail" },
];
const PAGE = 24;

export function filterCards(cards: SchemeCard[], q: string, benefitTypes: string[]) {
  const needle = q.trim().toLowerCase();
  return cards.filter((c) =>
    (!needle || c.scheme_name.toLowerCase().includes(needle) || c.categories.some((x) => x.toLowerCase().includes(needle))) &&
    (!benefitTypes.length || c.benefit_types.some((b) => benefitTypes.includes(b))));
}

export function ResultGroups({
  data, q, benefitTypes, isTracked, onToggle, trackLabel, idPrefix = "results",
}: {
  data: EvaluateResponse;
  q: string;
  benefitTypes: string[];
  isTracked: (s: SchemeCard) => boolean;
  onToggle: (s: SchemeCard) => void;
  trackLabel?: [string, string];
  idPrefix?: string;
}) {
  const { t } = useTranslation();
  const [active, setActive] = useState<GroupKey>(data.totals.likely_eligible ? "likely_eligible" : "possibly_eligible");
  const [limit, setLimit] = useState(PAGE);
  const filtered = useMemo(
    () => Object.fromEntries(GROUPS.map((g) => [g.key, filterCards(data[g.key], q, benefitTypes)])) as Record<GroupKey, SchemeCard[]>,
    [data, q, benefitTypes],
  );
  const cards = filtered[active];

  const onKey = (e: React.KeyboardEvent, i: number) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const next = GROUPS[(i + (e.key === "ArrowRight" ? 1 : GROUPS.length - 1)) % GROUPS.length];
    setActive(next.key);
    setLimit(PAGE);
    document.getElementById(`${idPrefix}-tab-${next.key}`)?.focus();
  };

  return (
    <div>
      <div role="tablist" aria-label={t("results.groups_label")} className="grid gap-2 sm:grid-cols-3">
        {GROUPS.map((g, i) => {
          const selected = active === g.key;
          const Icon = g.icon;
          return (
            <button
              key={g.key} id={`${idPrefix}-tab-${g.key}`} role="tab" aria-selected={selected} aria-controls={`${idPrefix}-panel`}
              tabIndex={selected ? 0 : -1} onKeyDown={(e) => onKey(e, i)} data-testid={`group-${g.key}`}
              onClick={() => { setActive(g.key); setLimit(PAGE); }}
              className={cx("flex items-center gap-3 rounded-2xl border p-4 text-left transition",
                selected ? "border-brand bg-surface shadow-glass ring-2 ring-brand/20" : "border-line bg-surface/60 hover:bg-surface")}
            >
              <Icon aria-hidden className={cx("h-6 w-6 shrink-0", g.cls)} />
              <span className="min-w-0">
                <span className="block text-sm font-semibold leading-tight">{t(`results.group.${g.key}`)}</span>
                <span className="block text-2xl font-bold tabular-nums">
                  {filtered[g.key].length}
                  {filtered[g.key].length !== data[g.key].length && <span className="ml-1 text-xs font-medium text-muted">/ {data[g.key].length}</span>}
                </span>
              </span>
            </button>
          );
        })}
      </div>

      <div id={`${idPrefix}-panel`} role="tabpanel" aria-labelledby={`${idPrefix}-tab-${active}`} className="mt-5">
        <h2 className="sr-only">{t(`results.group.${active}`)}</h2>
        <p className="mb-3 text-sm text-muted">{t(`results.group_hint.${active}`)}</p>
        {cards.length === 0 ? (
          <p className="card p-6 text-center text-muted">{t("results.empty")}</p>
        ) : (
          <motion.ul key={active + q + benefitTypes.join()} initial="hidden" animate="show" variants={listStagger} className="grid gap-3 md:grid-cols-2">
            {cards.slice(0, limit).map((s) => (
              <SchemeCardView key={s.scheme_id} s={s} tracked={isTracked(s)} onToggleTrack={() => onToggle(s)} trackLabel={trackLabel} />
            ))}
          </motion.ul>
        )}
        {cards.length > limit && (
          <div className="mt-5 text-center">
            <button className="btn-ghost" onClick={() => setLimit((l) => l + PAGE)}>
              {t("results.show_more", { count: Math.min(PAGE, cards.length - limit), remaining: cards.length - limit })}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
