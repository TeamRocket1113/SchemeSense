import { useQuery } from "@tanstack/react-query";
import { Languages, ShieldAlert } from "lucide-react";
import { useTranslation } from "react-i18next";
import { api } from "../../api/client";
import type { Section } from "../../api/types";
import { currentLang } from "../../i18n";

/**
 * A scheme section with its on-demand machine translation (rule 14).
 * The official English text is always shown; the translation sits beside it, labelled as an
 * unreviewed machine translation. A translation the number guard rejected is never shown.
 */
export function TranslatedSection({ s, requested, onRequest }: { s: Section; requested: boolean; onRequest: () => void }) {
  const { t } = useTranslation();
  const lang = currentLang();
  const target = lang === "en" ? null : lang;
  const q = useQuery({
    queryKey: ["translate-section", s.section_id, target],
    queryFn: async () => (await api.translateSections([s.section_id], target!))[0],
    enabled: !!target && requested,
    staleTime: Infinity,
    gcTime: Infinity,
  });

  const english = (
    <div>
      {target && <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">{t("translate.official_english")}</p>}
      <p className="whitespace-pre-line text-sm leading-relaxed" lang="en">{s.cleaned_text}</p>
    </div>
  );
  if (!target) return english;

  return (
    <div className="grid gap-4 md:grid-cols-2">
      {english}
      <div className="border-t border-line pt-3 md:border-l md:border-t-0 md:pl-4 md:pt-0">
        <p className="mb-1 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-muted">
          <Languages aria-hidden className="h-3.5 w-3.5" />{t("translate.machine")}
        </p>
        {!requested && (
          <button type="button" className="btn-ghost btn-sm" onClick={onRequest} data-testid="translate-section">
            {t("translate.show")}
          </button>
        )}
        {requested && q.isLoading && <p className="text-sm text-muted" role="status">{t("translate.loading")}</p>}
        {requested && q.isError && <p className="text-sm text-muted">{t("translate.error")}</p>}
        {q.data?.translated_text && (
          <>
            <p className="whitespace-pre-line text-sm leading-relaxed" lang={target} data-testid="section-translation">{q.data.translated_text}</p>
            <p className="mt-2 text-xs text-muted">
              {q.data.quality_status === "human_reviewed" ? t("translate.reviewed") : t("translate.unreviewed")}
            </p>
          </>
        )}
        {q.data && !q.data.translated_text && (
          <p className="flex items-start gap-1.5 text-sm text-muted" data-testid="translation-fallback">
            <ShieldAlert aria-hidden className="mt-0.5 h-4 w-4 shrink-0" />
            {q.data.status === "rejected" ? t("translate.rejected") : t("translate.unavailable")}
          </p>
        )}
      </div>
    </div>
  );
}
