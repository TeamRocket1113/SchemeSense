import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, ChevronDown, Lock, Trash2 } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useLocation, useNavigate } from "react-router-dom";
import { useFieldMap, useFollowUp, useProfileSchema } from "../api/queries";
import type { ProfileValue } from "../api/types";
import { ApplicantTypeSelect } from "../components/ApplicantType";
import { CardSkeletons, Disclaimer, ErrorNote, PageHeader } from "../components/Common";
import { FieldInput } from "../components/FieldInput";
import { FollowUpCard } from "../features/FollowUpCard";
import { isSet } from "../lib/format";
import { clearSession, profileStore, skippedStore, useStore } from "../state/store";

export const CORE_FIELDS = [
  "state", "age", "gender", "social_category", "annual_family_income",
  "student_status", "education_level", "current_course_level", "occupation",
];
const GROUP_ORDER = ["location", "personal", "income", "education", "work", "family", "other"];

export default function ProfilePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation() as { state?: { fromEvent?: string } };
  const schema = useProfileSchema();
  const fields = useFieldMap();
  const [profile, setProfile] = useStore(profileStore);
  const [skipped, setSkipped] = useStore(skippedStore);
  const [more, setMore] = useState(false);
  const followUp = useFollowUp(profile, skipped, isSet(profile.state as ProfileValue));

  const set = (attr: string, v: ProfileValue | undefined) => {
    setProfile((p) => {
      const next = { ...p };
      if (v === undefined) delete next[attr];
      else next[attr] = v;
      return next;
    });
    if (v !== undefined && skipped.includes(attr)) setSkipped(skipped.filter((s) => s !== attr));
  };

  if (schema.isError) return <ErrorNote error={schema.error} onRetry={() => schema.refetch()} />;
  if (!schema.data) return <CardSkeletons n={3} />;

  const isStudent = profile.student_status === true;
  const visibleCore = CORE_FIELDS.filter((a) => a !== "current_course_level" || isStudent);
  const others = schema.data.filter((f) => !CORE_FIELDS.includes(f.attribute));
  const answered = schema.data.filter((f) => isSet(profile[f.attribute] as ProfileValue)).length;
  const hasState = isSet(profile.state as ProfileValue);
  const domicileMatches = hasState && profile.domicile === profile.state;

  return (
    <div>
      <PageHeader title={t("profile.title")} lead={t("profile.lead")}>
        <button className="btn-ghost btn-sm" onClick={() => { clearSession(); }}>
          <Trash2 aria-hidden className="h-4 w-4" /> {t("profile.clear")}
        </button>
      </PageHeader>

      {location.state?.fromEvent && <Disclaimer className="mb-4">{t("profile.from_event")}</Disclaimer>}

      <div className="grid gap-6 lg:grid-cols-[1fr_22rem]">
        <form className="space-y-6" onSubmit={(e) => { e.preventDefault(); if (hasState) navigate("/results"); }}>
          <section className="card p-5 sm:p-6" aria-labelledby="core-title">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 id="core-title" className="text-xl font-semibold">{t("profile.core_title")}</h2>
              <span className="text-xs text-muted">{t("profile.answered", { count: answered })}</span>
            </div>
            <div className="mt-5 grid gap-5 sm:grid-cols-2">
              {visibleCore.map((a) => fields[a] && (
                <div key={a} className={a === "occupation" ? "sm:col-span-2" : undefined} data-testid={`field-${a}`}>
                  <FieldInput field={fields[a]} value={profile[a] as ProfileValue} onChange={(v) => set(a, v)} />
                  {a === "state" && hasState && (
                    <label className="mt-2 flex items-center gap-2 text-sm">
                      <input type="checkbox" className="h-4 w-4 accent-[rgb(var(--brand))]" checked={domicileMatches}
                        onChange={(e) => set("domicile", e.target.checked ? (profile.state as string) : undefined)} />
                      {t("profile.domicile_same", { state: profile.state as string })}
                    </label>
                  )}
                </div>
              ))}
            </div>
            {!hasState && <p className="mt-4 text-sm text-unknown" role="note">{t("profile.state_required")}</p>}
          </section>

          <section className="card p-5 sm:p-6">
            <button type="button" className="flex w-full items-center justify-between text-left" aria-expanded={more} onClick={() => setMore((m) => !m)}>
              <span>
                <span className="block text-xl font-semibold font-display">{t("profile.more_title")}</span>
                <span className="block text-sm text-muted">{t("profile.more_lead")}</span>
              </span>
              <ChevronDown aria-hidden className={`h-5 w-5 transition ${more ? "rotate-180" : ""}`} />
            </button>
            <AnimatePresence initial={false}>
              {more && (
                <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
                  <div className="mt-5 space-y-6">
                    <ApplicantTypeSelect value={profile.applicant_type} onChange={(v) => set("applicant_type", v === "individual" ? undefined : v)} />
                    {GROUP_ORDER.map((g) => {
                      const fs = others.filter((f) => f.group === g);
                      if (!fs.length) return null;
                      return (
                        <fieldset key={g}>
                          <legend className="mb-3 text-sm font-bold uppercase tracking-wide text-teal">{t(`profile.groups.${g}`)}</legend>
                          <div className="grid gap-5 sm:grid-cols-2">
                            {fs.map((f) => (
                              <div key={f.attribute} className={f.input_type === "enum_list" ? "sm:col-span-2" : undefined}>
                                <FieldInput field={f} value={profile[f.attribute] as ProfileValue} onChange={(v) => set(f.attribute, v)} />
                              </div>
                            ))}
                          </div>
                        </fieldset>
                      );
                    })}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </section>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="flex items-center gap-2 text-sm text-muted"><Lock aria-hidden className="h-4 w-4 text-teal" />{t("disclaimers.privacy")}</p>
            <button type="submit" className="btn-primary" disabled={!hasState} data-testid="see-results">
              {t("profile.see_results")} <ArrowRight aria-hidden className="h-4 w-4" />
            </button>
          </div>
        </form>

        <aside className="space-y-4 lg:sticky lg:top-24 lg:self-start">
          {hasState ? (
            <FollowUpCard
              question={followUp.data?.question}
              loading={followUp.isFetching}
              done={!!followUp.data?.done}
              possiblyCount={followUp.data?.possibly_eligible_count}
              onAnswer={(a, v) => set(a, v)}
              onSkip={(a) => setSkipped([...skipped, a])}
            />
          ) : (
            <div className="glass p-5 text-sm text-muted">{t("followup.needs_state")}</div>
          )}
          <Disclaimer>{t("disclaimers.results")}</Disclaimer>
        </aside>
      </div>
    </div>
  );
}
