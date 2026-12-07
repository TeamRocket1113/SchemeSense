import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { AlertTriangle, ExternalLink, FileText, GraduationCap } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import { Disclaimer, Skeleton } from "../../components/Common";
import { listStagger, rise } from "../../lib/motion";

/**
 * E2 (rule 16): shown when two or more tracked schemes are scholarships. Quotes each conflict
 * clause verbatim and links the official page; never decides whether a combination is allowed.
 * Amounts are ranges labelled "estimate", built by the backend from stated figures only.
 */
export function ScholarshipPanel({ schemeIds }: { schemeIds: string[] }) {
  const { t } = useTranslation();
  const q = useQuery({ queryKey: ["combination", schemeIds], queryFn: () => api.combination(schemeIds), enabled: schemeIds.length >= 2 });
  if (schemeIds.length < 2) return null;
  if (q.isLoading) return <Skeleton className="h-40" />;
  if (!q.data || q.data.scholarship_ids.length < 2) return null;
  const d = q.data;

  return (
    <section className="glass space-y-5 p-5 sm:p-6" aria-labelledby="sch-title" data-testid="scholarship-panel">
      <div>
        <h2 id="sch-title" className="flex items-center gap-2 text-xl font-semibold"><GraduationCap aria-hidden className="h-5 w-5 text-brand" />{t("scholarships.title")}</h2>
        <p className="mt-1 text-sm text-muted">{t("scholarships.lead", { count: d.scholarship_ids.length })}</p>
      </div>

      {d.warnings.length === 0 ? (
        <p className="rounded-xl border border-line bg-raised/60 p-3 text-sm">{t("scholarships.no_clauses")}</p>
      ) : (
        <motion.ul initial="hidden" animate="show" variants={listStagger} className="space-y-3">
          {d.warnings.map((w) => (
            <motion.li key={w.condition_id} variants={rise} className="rounded-2xl border-2 border-marigold/60 bg-marigold/10 p-4" role="alert" data-testid="conflict-warning">
              <p className="flex items-start gap-2 font-semibold">
                <AlertTriangle aria-hidden className="mt-0.5 h-5 w-5 shrink-0 text-marigold-ink" />
                <span>{t("scholarships.warning", { scheme: w.scheme_with_clause.scheme_name, others: w.other_schemes.map((o) => o.scheme_name).join(", ") })}</span>
              </p>
              <blockquote className="mt-3 border-l-4 border-marigold pl-3 text-sm italic" data-testid="conflict-clause">“{w.clause_text}”</blockquote>
              <div className="mt-3 flex flex-wrap gap-3 text-xs font-semibold">
                {w.source_section_id && (
                  <Link to={`/schemes/${w.scheme_with_clause.slug}?tab=sources#${w.source_section_id}`} className="inline-flex items-center gap-1">
                    <FileText aria-hidden className="h-3.5 w-3.5" />{t("breakdown.section_link", { id: w.source_section_id })}
                  </Link>
                )}
                {w.official_info_url && (
                  <a href={w.official_info_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1">
                    <ExternalLink aria-hidden className="h-3.5 w-3.5" />{t("scholarships.check_official")}<span className="sr-only">{t("common.opens_new_tab")}</span>
                  </a>
                )}
              </div>
            </motion.li>
          ))}
        </motion.ul>
      )}
      <Disclaimer>{t("disclaimers.scholarship_combination")}</Disclaimer>

      <div>
        <h3 className="text-base font-semibold">{t("scholarships.estimates_title")}</h3>
        <ul className="mt-3 grid gap-3 md:grid-cols-2">
          {d.estimates.map((e) => (
            <li key={e.scheme_id} className="card p-4" data-testid="estimate">
              <p className="font-semibold">{e.scheme_name}</p>
              {e.ranges.length === 0 && <p className="mt-2 text-sm text-muted">{e.amount_note ?? t("scholarships.not_stated")}</p>}
              <ul className="mt-2 space-y-1.5">
                {e.ranges.map((r, i) => (
                  <li key={i} className="flex flex-wrap items-center gap-2 text-sm">
                    <span className="rounded-md bg-marigold/20 px-1.5 py-0.5 text-[11px] font-bold uppercase tracking-wide text-marigold-ink">{t("scholarships.estimate")}</span>
                    <span className="font-semibold">{r.text}</span>
                  </li>
                ))}
              </ul>
              {e.outlay_items.length > 0 && <p className="mt-2 text-xs text-muted">{t("scheme.outlay")}</p>}
            </li>
          ))}
        </ul>
        {d.combined.length > 0 && (
          <div className="mt-4 rounded-xl border border-line p-4">
            {d.combined.map((c, i) => (
              <p key={i} className="flex flex-wrap items-center gap-2 text-sm">
                <span className="rounded-md bg-marigold/20 px-1.5 py-0.5 text-[11px] font-bold uppercase tracking-wide text-marigold-ink">{t("scholarships.estimate")}</span>
                <span className="font-semibold">{c.label}:</span> {c.text}
              </p>
            ))}
          </div>
        )}
        <Disclaimer className="mt-3">{t("disclaimers.benefit_estimate")}</Disclaimer>
      </div>
    </section>
  );
}
