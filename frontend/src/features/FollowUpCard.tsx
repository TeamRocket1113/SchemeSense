import { AnimatePresence, motion } from "framer-motion";
import { Lightbulb, SkipForward } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import type { FollowUpQuestion, ProfileValue } from "../api/types";
import { Skeleton } from "../components/Common";
import { FieldInput } from "../components/FieldInput";
import { ease } from "../lib/motion";

/**
 * Smart follow-up (C2, rule 9): one question at a time, the structured attribute that is unknown
 * in the most still-possible schemes. The count comes from the engine, never estimated here.
 */
export function FollowUpCard({
  question, loading, done, possiblyCount, onAnswer, onSkip, subject, testId = "follow-up",
}: {
  question: FollowUpQuestion | null | undefined;
  loading: boolean;
  done: boolean;
  possiblyCount?: number;
  onAnswer: (attribute: string, value: ProfileValue) => void;
  onSkip: (attribute: string) => void;
  subject?: string;
  testId?: string;
}) {
  const { t } = useTranslation();
  const [value, setValue] = useState<ProfileValue | undefined>(undefined);
  useEffect(() => setValue(undefined), [question?.attribute, subject]);

  return (
    <section className="glass relative overflow-hidden p-5" aria-live="polite" aria-labelledby={`${testId}-title`} data-testid={testId}>
      <div aria-hidden className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-brand via-teal to-marigold" />
      <h2 id={`${testId}-title`} className="flex items-center gap-2 text-base font-semibold">
        <Lightbulb aria-hidden className="h-5 w-5 text-marigold-ink" /> {t("followup.title")}
      </h2>
      {loading && !question ? (
        <div className="mt-4 space-y-3"><Skeleton className="h-5 w-3/4" /><Skeleton className="h-11 w-full" /></div>
      ) : done || !question ? (
        <p className="mt-3 text-sm text-muted">{t("followup.done", { count: possiblyCount ?? 0 })}</p>
      ) : (
        <AnimatePresence mode="wait">
          <motion.form
            key={`${subject ?? ""}:${question.attribute}`}
            initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.25, ease }}
            className="mt-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (value !== undefined) onAnswer(question.attribute, value);
            }}
          >
            {subject && <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-teal">{subject}</p>}
            <p className="mb-3 font-medium">{question.question_text}</p>
            <FieldInput field={question} value={value} onChange={setValue} hideLabel />
            <p className="mt-3 inline-flex items-center gap-1.5 rounded-full bg-marigold/15 px-3 py-1 text-xs font-semibold text-marigold-ink" data-testid={`${testId}-resolves`}>
              {t("followup.resolves", { count: question.resolves_count })}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              <button type="submit" className="btn-primary btn-sm" disabled={value === undefined} data-testid={`${testId}-save`}>{t("followup.save")}</button>
              <button type="button" className="btn-ghost btn-sm" onClick={() => onSkip(question.attribute)}>
                <SkipForward aria-hidden className="h-3.5 w-3.5" /> {t("followup.skip")}
              </button>
            </div>
          </motion.form>
        </AnimatePresence>
      )}
    </section>
  );
}
