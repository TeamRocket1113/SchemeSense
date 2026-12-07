import { motion } from "framer-motion";
import { CalendarClock, ChevronDown } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import type { ChecklistItem, ChecklistResponse, ReqLevel } from "../../api/types";
import { ProgressRing, SchemeLinks } from "../../components/Common";
import { cx } from "../../lib/format";
import { listStagger, rise } from "../../lib/motion";
import { ApplySteps } from "../../pages/SchemePage";

const LEVELS: ReqLevel[] = ["mandatory", "conditional", "optional"];

/** Animated tick box. Tick boxes only: nothing is uploaded or stored beyond this session (rule 12). */
function Tick({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <label className="relative grid h-7 w-7 shrink-0 cursor-pointer place-items-center">
      {/* The real checkbox sits on top (invisible) so every click and tap reaches it. */}
      <input type="checkbox" className="peer absolute inset-0 z-10 m-0 cursor-pointer opacity-0" checked={checked} onChange={(e) => onChange(e.target.checked)} aria-label={label} />
      <span className={cx("pointer-events-none absolute inset-0 rounded-lg border-2 transition peer-focus-visible:ring-4 peer-focus-visible:ring-marigold/60",
        checked ? "border-teal bg-teal" : "border-line bg-surface")} aria-hidden />
      <svg viewBox="0 0 24 24" className="pointer-events-none relative h-4 w-4" aria-hidden>
        {/* The tick draws itself: stroke-dashoffset animates from the path length to 0. */}
        <path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="rgb(var(--surface))" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round"
          strokeDasharray={24} strokeDashoffset={checked ? 0 : 24} className="transition-[stroke-dashoffset] duration-300 ease-out" />
      </svg>
    </label>
  );
}

export function ChecklistView({
  data, ticks, onTick, chips,
}: {
  data: ChecklistResponse;
  ticks: Record<string, boolean>;
  onTick: (key: string, v: boolean) => void;
  /** "Needed by" chips for an item (scheme chips, or member + scheme chips for a household). */
  chips: (it: ChecklistItem) => ReactNode;
}) {
  const { t } = useTranslation();
  const done = data.items.filter((i) => ticks[i.checklist_key]).length;
  const mandatory = data.items.filter((i) => i.requirement_level === "mandatory");
  const mandatoryDone = mandatory.filter((i) => ticks[i.checklist_key]).length;
  return (
    <div className="space-y-6" data-testid="checklist">
      <div className="glass flex flex-wrap items-center gap-5 p-5">
        <ProgressRing value={done} total={data.items.length} label={t("checklist.progress_label", { done, total: data.items.length })} />
        <div>
          <p className="font-semibold">{t("checklist.progress", { done, total: data.items.length })}</p>
          <p className="text-sm text-muted">{t("checklist.progress_mandatory", { done: mandatoryDone, total: mandatory.length })}</p>
        </div>
        <dl className="ml-auto flex gap-2 text-center text-xs">
          {LEVELS.map((l) => (
            <div key={l} className="rounded-xl bg-raised px-3 py-1.5"><dt className="text-muted">{t(`checklist.level.${l}`)}</dt><dd className="text-lg font-bold">{data.counts[l]}</dd></div>
          ))}
        </dl>
      </div>

      {LEVELS.map((level) => {
        const items = data.items.filter((i) => i.requirement_level === level);
        if (!items.length) return null;
        return (
          <section key={level} aria-labelledby={`lvl-${level}`}>
            <h2 id={`lvl-${level}`} className="section-title">{t(`checklist.level_title.${level}`)}</h2>
            <p className="text-sm text-muted">{t(`checklist.level_hint.${level}`)}</p>
            <motion.ul initial="hidden" animate="show" variants={listStagger} className="mt-3 space-y-2">
              {items.map((it) => {
                const checked = !!ticks[it.checklist_key];
                return (
                  <motion.li key={it.checklist_key} variants={rise} className={cx("card flex gap-3 p-4 transition", checked && "border-teal/50 bg-teal/5")} data-testid="checklist-item">
                    <Tick checked={checked} onChange={(v) => onTick(it.checklist_key, v)} label={it.display_name} />
                    <div className="min-w-0 flex-1">
                      <p className={cx("font-semibold", checked && "text-muted line-through decoration-teal decoration-2")}>{it.display_name}</p>
                      {it.applicable_conditions.length > 0 && <p className="mt-1 text-xs text-muted">{t("checklist.when", { what: it.applicable_conditions.slice(0, 2).join("; ") })}</p>}
                      {it.alternatives.length > 0 && <p className="mt-1 text-xs text-muted">{t("checklist.alternatives", { list: it.alternatives.map((a) => a.display_name).join(", ") })}</p>}
                      <div className="mt-2 flex flex-wrap items-center gap-1.5">
                        <span className="text-xs font-semibold text-muted">{t("checklist.needed_by")}</span>
                        {chips(it)}
                      </div>
                    </div>
                  </motion.li>
                );
              })}
            </motion.ul>
          </section>
        );
      })}

      <section aria-labelledby="steps-title">
        <h2 id="steps-title" className="section-title">{t("checklist.steps_title")}</h2>
        <div className="mt-3 space-y-2">
          {data.schemes.map((s) => (
            <details key={s.scheme_id} className="card group p-4 print:open" open={data.schemes.length === 1}>
              <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2">
                <ChevronDown aria-hidden className="h-4 w-4 transition group-open:rotate-180" />
                <span className="font-semibold">{s.scheme_name}</span>
                {s.deadline_note && <span className="chip"><CalendarClock aria-hidden className="h-3 w-3" />{t("links.deadline_note")}</span>}
              </summary>
              <div className="mt-4 flex flex-wrap gap-2 no-print">
                <SchemeLinks applyUrl={s.apply_url} officialUrl={s.official_info_url} />
                <Link to={`/schemes/${s.slug}?tab=apply`} className="btn-ghost btn-sm">{t("checklist.open_scheme")}</Link>
              </div>
              <div className="mt-4"><ApplySteps byMode={s.by_mode} /></div>
            </details>
          ))}
        </div>
      </section>
    </div>
  );
}
