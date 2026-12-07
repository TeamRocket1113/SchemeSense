import { AnimatePresence, motion } from "framer-motion";
import { ChevronDown, CircleSlash, FileText, GitBranch, Layers } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import type { ConditionView, ExplainResponse, GroupNode } from "../../api/types";
import { ConfidenceMeter, StatusBadge, TriBadge, VerificationBadge } from "../../components/Badges";
import { Disclaimer } from "../../components/Common";
import { cx } from "../../lib/format";
import { listStagger, rowReveal } from "../../lib/motion";

/**
 * Eligibility breakdown (C1, rule 4): every condition with its requirement, the user's value, the
 * result, the source sentence, section link, extraction confidence and verification status.
 * AND/OR groups are drawn as nested, labelled boxes. Decisions come only from the engine.
 */
export function Breakdown({
  data, slug, onDeclare,
}: { data: ExplainResponse; slug: string; onDeclare: (conditionId: string, answer: boolean | undefined) => void }) {
  const { t } = useTranslation();
  const s = data.scheme;
  const failed = s.failed_conditions;
  const unknown = s.unknown_conditions;
  return (
    <div className="space-y-5" data-testid="breakdown">
      <div className="glass flex flex-wrap items-center gap-4 p-4 sm:p-5">
        <StatusBadge status={s.status} className="px-3 py-1.5 text-sm" />
        <div className="min-w-0 flex-1">
          <p className="font-semibold" data-testid="display-label">{s.display_label}</p>
          <p className="text-sm text-muted">
            {s.status === "NOT_ELIGIBLE" && t("breakdown.summary_fail", { list: Array.from(new Set(failed.map((c) => c.attribute_label))).join(", ") })}
            {s.status === "POSSIBLY_ELIGIBLE" && !s.no_rules_extracted && t("breakdown.summary_unknown", { list: Array.from(new Set(unknown.map((c) => c.attribute_label))).join(", ") })}
            {(s.status === "LIKELY_ELIGIBLE_VERIFICATION_REQUIRED" || s.status === "ELIGIBLE") && t("breakdown.summary_pass")}
            {s.status === "NOT_APPLICABLE" && s.reason}
          </p>
        </div>
        <dl className="flex gap-3 text-center text-xs">
          {(["pass", "fail", "unknown"] as const).map((k) => (
            <div key={k} className="rounded-xl bg-raised px-3 py-1.5">
              <dt className="text-muted">{t(`tri.${k}`)}</dt>
              <dd className="text-lg font-bold tabular-nums">{s.counts[k]}</dd>
            </div>
          ))}
        </dl>
      </div>
      <p className="text-xs text-muted">{t("breakdown.counts_note")}</p>

      {s.no_rules_extracted && <Disclaimer tone="warn">{t("breakdown.no_rules")}</Disclaimer>}
      {data.roots.length === 0 && !s.no_rules_extracted && <p className="text-sm text-muted">{t("breakdown.no_roots")}</p>}

      <div className="space-y-4">
        {data.roots.map((g) => <GroupBox key={g.group_id} g={g} slug={slug} onDeclare={onDeclare} depth={0} />)}
      </div>
      <Disclaimer>{t("disclaimers.results")}</Disclaimer>
    </div>
  );
}

function GroupBox({ g, slug, onDeclare, depth }: { g: GroupNode; slug: string; onDeclare: (id: string, a: boolean | undefined) => void; depth: number }) {
  const { t } = useTranslation();
  const [showText, setShowText] = useState(false);
  const isOr = g.operator === "OR";
  return (
    <section
      className={cx("rounded-2xl border p-3 sm:p-4", depth === 0 ? "bg-surface" : "bg-raised/40",
        isOr ? "border-dashed border-teal/60" : "border-line", !g.is_mandatory && "opacity-80")}
      aria-label={g.label_text} data-testid="logic-group" data-operator={g.operator}
    >
      <header className="mb-3 flex flex-wrap items-center gap-2">
        <span className={cx("inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-bold uppercase tracking-wide",
          isOr ? "bg-teal/15 text-teal" : "bg-brand/10 text-brand")}>
          {isOr ? <GitBranch aria-hidden className="h-3.5 w-3.5" /> : <Layers aria-hidden className="h-3.5 w-3.5" />}
          {g.label_text}
        </span>
        {g.group_label && <span className="text-sm font-medium">{g.group_label}</span>}
        {!g.is_mandatory && <span className="chip"><CircleSlash aria-hidden className="h-3 w-3" />{t("breakdown.not_decisive")}</span>}
        <span className="ml-auto"><TriBadge result={g.result} /></span>
      </header>
      {g.original_source_text && (
        <div className="mb-3">
          <button className="text-xs font-semibold text-brand" aria-expanded={showText} onClick={() => setShowText((v) => !v)}>
            {t(showText ? "breakdown.hide_group_text" : "breakdown.show_group_text")}
          </button>
          {showText && <blockquote className="mt-2 border-l-4 border-teal/50 pl-3 text-sm text-muted">{g.original_source_text}</blockquote>}
        </div>
      )}

      {g.conditions.length > 0 && (
        <div className="overflow-hidden rounded-xl border border-line">
          <table className="w-full text-sm">
            <thead className="hidden bg-raised text-left text-xs uppercase tracking-wide text-muted md:table-header-group">
              <tr>
                <th scope="col" className="px-3 py-2 font-semibold">{t("breakdown.col_condition")}</th>
                <th scope="col" className="px-3 py-2 font-semibold">{t("breakdown.col_requirement")}</th>
                <th scope="col" className="px-3 py-2 font-semibold">{t("breakdown.col_value")}</th>
                <th scope="col" className="px-3 py-2 font-semibold">{t("breakdown.col_result")}</th>
                <th scope="col" className="w-10 px-2 py-2"><span className="sr-only">{t("breakdown.col_details")}</span></th>
              </tr>
            </thead>
            <motion.tbody initial="hidden" whileInView="show" viewport={{ once: true }} variants={listStagger}>
              {g.conditions.map((c) => <ConditionRow key={c.condition_id} c={c} slug={slug} onDeclare={onDeclare} />)}
            </motion.tbody>
          </table>
        </div>
      )}

      {g.children.length > 0 && (
        <div className={cx("mt-3 space-y-3", depth < 3 && "sm:pl-4")}>
          {g.children.map((ch) => <GroupBox key={ch.group_id} g={ch} slug={slug} onDeclare={onDeclare} depth={depth + 1} />)}
        </div>
      )}
    </section>
  );
}

function ConditionRow({ c, slug, onDeclare }: { c: ConditionView; slug: string; onDeclare: (id: string, a: boolean | undefined) => void }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const isDecl = c.evaluation_mode === "self_declaration";
  const detailsId = `cond-${c.condition_id}`;
  const answered = c.user_value === true ? true : c.user_value === false ? false : undefined;
  return (
    <>
      <motion.tr variants={rowReveal} className={cx("grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 border-t border-line px-3 py-3 first:border-t-0 md:table-row md:p-0",
        !c.is_mandatory && "text-muted")} data-testid="condition-row" data-result={c.result}>
        <th scope="row" className="col-span-2 text-left font-semibold md:px-3 md:py-3 md:align-top">
          {isDecl ? (c.question_text ?? c.original_source_sentence) : c.attribute_label}
          <span className="mt-1 flex flex-wrap gap-1 text-[11px] font-medium">
            {isDecl && <span className="chip">{t("breakdown.self_declaration")}</span>}
            {c.is_exclusion && <span className="chip">{t("breakdown.exclusion")}</span>}
            {!c.is_mandatory && <span className="chip">{t("breakdown.not_decisive")}</span>}
          </span>
        </th>
        <td className="text-muted md:px-3 md:py-3 md:align-top">
          <span className="md:hidden font-semibold text-ink">{t("breakdown.col_requirement")}: </span>{c.requirement_text}
        </td>
        <td className="row-span-2 self-center md:hidden"><TriBadge result={c.result} /></td>
        <td className="md:px-3 md:py-3 md:align-top">
          <span className="md:hidden font-semibold">{t("breakdown.col_value")}: </span>
          {isDecl ? (
            <span className="inline-flex gap-1.5" role="group" aria-label={t("breakdown.declare_label")}>
              {[true, false].map((v) => (
                <button key={String(v)} className={cx("chip px-3 py-1", answered === v && "border-brand bg-brand text-on-brand")}
                  aria-pressed={answered === v} onClick={() => onDeclare(c.condition_id, answered === v ? undefined : v)} data-testid={`declare-${v ? "yes" : "no"}`}>
                  {t(v ? "common.yes" : "common.no")}
                </button>
              ))}
            </span>
          ) : (
            c.user_value_text ?? <span className="text-unknown">{t("breakdown.not_provided")}</span>
          )}
        </td>
        <td className="hidden md:table-cell md:px-3 md:py-3 md:align-top"><TriBadge result={c.result} /></td>
        <td className="col-span-2 md:px-2 md:py-3 md:align-top">
          <button className="inline-flex items-center gap-1 text-xs font-semibold text-brand md:p-1" aria-expanded={open} aria-controls={detailsId}
            onClick={() => setOpen((o) => !o)} data-testid="expand-condition">
            <span className="md:sr-only">{t("breakdown.source")}</span>
            <ChevronDown aria-hidden className={cx("h-4 w-4 transition", open && "rotate-180")} />
            <span className="sr-only">{c.attribute_label}</span>
          </button>
        </td>
      </motion.tr>
      <tr className={cx(!open && "hidden")} id={detailsId}>
        <td colSpan={5} className="block px-3 pb-4 md:table-cell">
          <AnimatePresence>
            {open && (
              <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }}
                className="space-y-3 overflow-hidden rounded-xl bg-raised/60 p-3" data-testid="condition-details">
                <blockquote className="border-l-4 border-marigold pl-3 text-sm italic text-ink">“{c.original_source_sentence}”</blockquote>
                {c.reason_text && <p className="text-xs text-muted">{c.reason_text}</p>}
                <div className="flex flex-wrap items-center gap-3">
                  {c.source_section_id && (
                    <Link to={`/schemes/${slug}?tab=sources#${c.source_section_id}`} className="inline-flex items-center gap-1 text-xs font-semibold">
                      <FileText aria-hidden className="h-3.5 w-3.5" />{t("breakdown.section_link", { id: c.source_section_id })}
                    </Link>
                  )}
                  <ConfidenceMeter value={c.extraction_confidence} />
                  <VerificationBadge status={c.verification_status} />
                </div>
                <p className="text-xs text-muted">{c.line}</p>
              </motion.div>
            )}
          </AnimatePresence>
        </td>
      </tr>
    </>
  );
}
