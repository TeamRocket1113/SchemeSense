import { motion } from "framer-motion";
import { CalendarClock, Check, ListChecks, Plus } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import type { ConditionView, SchemeCard } from "../api/types";
import { StatusBadge, VerificationBadge } from "../components/Badges";
import { SchemeLinks } from "../components/Common";
import { cx } from "../lib/format";
import { rise } from "../lib/motion";

/** One-line "why", built only from engine condition rows (numbers rendered by the backend). */
export function useWhyLine() {
  const { t } = useTranslation();
  const short = (c: ConditionView) =>
    c.evaluation_mode === "self_declaration"
      ? t("card.declaration")
      : c.user_value_text
        ? t("card.fail_item", { label: c.attribute_label, requirement: c.requirement_text, value: c.user_value_text })
        : t("card.need_item", { label: c.attribute_label, requirement: c.requirement_text });
  return (s: SchemeCard): string => {
    if (s.status === "NOT_ELIGIBLE") {
      const f = s.failed_conditions;
      if (!f.length) return s.display_label;
      return t("card.fails", { what: short(f[0]) }) + (f.length > 1 ? " " + t("card.more", { count: f.length - 1 }) : "");
    }
    if (s.status === "POSSIBLY_ELIGIBLE") {
      if (s.no_rules_extracted) return t("card.no_rules");
      const labels = Array.from(new Set(s.unknown_conditions.map((c) =>
        c.evaluation_mode === "self_declaration" ? t("card.declaration") : c.attribute_label)));
      return t("card.needs", { what: labels.slice(0, 3).join(", ") }) + (labels.length > 3 ? " " + t("card.more", { count: labels.length - 3 }) : "");
    }
    if (s.status === "NOT_APPLICABLE") return s.reason ?? s.display_label;
    return t("card.all_pass", { count: s.counts.pass });
  };
}

export function SchemeCardView({
  s, tracked, onToggleTrack, trackLabel, extra,
}: {
  s: SchemeCard;
  tracked: boolean;
  onToggleTrack: () => void;
  trackLabel?: [string, string];
  extra?: React.ReactNode;
}) {
  const { t } = useTranslation();
  const why = useWhyLine();
  const [addLabel, addedLabel] = trackLabel ?? [t("card.add_checklist"), t("card.in_checklist")];
  return (
    <motion.li variants={rise} layout="position" className="card flex flex-col gap-3 p-4 sm:p-5" data-testid="scheme-card" data-status={s.status}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <h3 className="font-sans text-base font-semibold leading-snug">
            <Link to={`/schemes/${s.slug}?tab=eligibility`} className="text-ink">{s.scheme_name}</Link>
          </h3>
          <p className="mt-1 text-xs text-muted">
            {s.state === "Pan India" ? t("common.central") : s.state}
            {s.categories.length > 0 && <> · {s.categories.slice(0, 2).join(", ")}</>}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <StatusBadge status={s.status} short />
          <VerificationBadge status={s.verification_status} />
        </div>
      </div>
      <p className={cx("text-sm", s.status === "NOT_ELIGIBLE" ? "text-fail" : s.status === "POSSIBLY_ELIGIBLE" ? "text-ink" : "text-pass")} data-testid="why">
        {why(s)}
      </p>
      {s.deadline_note && (
        <p className="flex items-center gap-1.5 text-xs text-muted"><CalendarClock aria-hidden className="h-3.5 w-3.5" />{t("links.deadline_note")}</p>
      )}
      {extra}
      <div className="mt-auto flex flex-wrap gap-2 pt-1">
        <SchemeLinks applyUrl={s.apply_url} officialUrl={s.official_info_url} />
        <Link to={`/schemes/${s.slug}?tab=eligibility`} className="btn-ghost btn-sm" data-testid="view-breakdown">
          <ListChecks aria-hidden className="h-4 w-4" /> {t("card.breakdown")}
        </Link>
        <button className={cx("btn-sm", tracked ? "btn-accent" : "btn-ghost")} aria-pressed={tracked} onClick={onToggleTrack} data-testid="track">
          {tracked ? <Check aria-hidden className="h-4 w-4" /> : <Plus aria-hidden className="h-4 w-4" />}
          {tracked ? addedLabel : addLabel}
          <span className="sr-only">: {s.scheme_name}</span>
        </button>
      </div>
    </motion.li>
  );
}
