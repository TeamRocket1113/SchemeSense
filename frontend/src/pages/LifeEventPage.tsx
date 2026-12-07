import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { ArrowRight, Pencil } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "../api/client";
import { useCategories, useFieldMap, useLifeEvents } from "../api/queries";
import type { Profile, ProfileValue } from "../api/types";
import { ApplicantTypeSelect } from "../components/ApplicantType";
import { CardSkeletons, Disclaimer, ErrorNote, PageHeader } from "../components/Common";
import { FieldInput } from "../components/FieldInput";
import { lifeEventIcon } from "../features/lifeEventIcons";
import { cx, formatProfileValue } from "../lib/format";
import { listStagger, rise } from "../lib/motion";
import { profileStore, resultFiltersStore, useStore } from "../state/store";

/**
 * Life-event entry point (E4, rule 18): shows every pre-filled field, editable, before anything is
 * evaluated. Nothing is silently assumed; the user confirms and continues to the profile form.
 */
export default function LifeEventPage() {
  const { eventId = "" } = useParams();
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [profile] = useStore(profileStore);
  const fields = useFieldMap();
  const events = useLifeEvents();
  const cats = useCategories();
  const event = events.data?.find((e) => e.id === eventId);

  const proposal = useQuery({
    queryKey: ["life-event", eventId],
    queryFn: () => api.applyLifeEvent(eventId, profileStore.get()),
    staleTime: 0,
  });
  const [draft, setDraft] = useState<Profile | null>(null);
  const [categories, setCategories] = useState<string[]>([]);
  useEffect(() => {
    if (proposal.data) {
      setDraft(proposal.data.proposed_profile);
      setCategories(proposal.data.filters.categories);
    }
  }, [proposal.data]);

  if (proposal.isError) return <ErrorNote error={proposal.error} onRetry={() => proposal.refetch()} />;
  if (!proposal.data || !draft) return <CardSkeletons n={3} />;
  const p = proposal.data;
  const Icon = lifeEventIcon(event?.icon ?? "");
  const set = (attr: string, v: ProfileValue | undefined) => setDraft((d) => ({ ...d, [attr]: v }));

  const confirm = () => {
    profileStore.set(draft);
    resultFiltersStore.set((f) => ({ ...f, categories, level: p.filters.level }));
    navigate("/profile", { state: { fromEvent: eventId } });
  };

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title={t(`events.${eventId}.title`, { defaultValue: event?.title ?? eventId })}
        lead={t(`events.${eventId}.description`, { defaultValue: event?.description ?? "" })}
      >
        <span className="grid h-14 w-14 place-items-center rounded-2xl bg-brand/10 text-brand"><Icon aria-hidden className="h-7 w-7" /></span>
      </PageHeader>

      <Disclaimer tone="warn" className="mb-6">{t("life_event.note")}</Disclaimer>

      <motion.section initial="hidden" animate="show" variants={listStagger} className="glass p-5 sm:p-6" aria-labelledby="prefill-title" data-testid="prefill">
        <h2 id="prefill-title" className="flex items-center gap-2 text-xl font-semibold">
          <Pencil aria-hidden className="h-5 w-5 text-teal" /> {t("life_event.prefilled_title")}
        </h2>
        <p className="mt-1 text-sm text-muted">{t("life_event.prefilled_lead")}</p>
        <div className="mt-5 space-y-5">
          {p.changed_fields.length === 0 && <p className="text-sm text-muted">{t("life_event.nothing_changed")}</p>}
          {p.changed_fields.map((c) => (
            <motion.div key={c.attribute} variants={rise} className="rounded-xl border border-teal/40 bg-teal/5 p-4" data-testid={`prefill-${c.attribute}`}>
              {c.attribute === "applicant_type" ? (
                <ApplicantTypeSelect value={draft.applicant_type} onChange={(v) => set("applicant_type", v)} />
              ) : fields[c.attribute] ? (
                <FieldInput field={fields[c.attribute]} value={draft[c.attribute] as ProfileValue} onChange={(v) => set(c.attribute, v)} />
              ) : null}
              <p className="hint mt-2">
                {t("life_event.was", { value: formatProfileValue(fields[c.attribute], c.from, t("profile.none"), t("common.yes"), t("common.no"), t("units.hectare_short")) === "—" ? t("common.not_answered") : formatProfileValue(fields[c.attribute], c.from, t("profile.none"), t("common.yes"), t("common.no"), t("units.hectare_short")) })}
              </p>
            </motion.div>
          ))}
        </div>
      </motion.section>

      {p.prompts.length > 0 && (
        <section className="card mt-6 p-5 sm:p-6" aria-labelledby="prompts-title">
          <h2 id="prompts-title" className="text-xl font-semibold">{t("life_event.prompts_title")}</h2>
          <p className="mt-1 text-sm text-muted">{t("life_event.prompts_lead")}</p>
          <div className="mt-5 grid gap-5 sm:grid-cols-2">
            {p.prompts.map((q) => (
              <FieldInput key={q.attribute} field={fields[q.attribute] ?? { ...q }} value={draft[q.attribute] as ProfileValue} onChange={(v) => set(q.attribute, v)} />
            ))}
          </div>
        </section>
      )}

      <section className="card mt-6 p-5 sm:p-6" aria-labelledby="filters-title">
        <h2 id="filters-title" className="text-xl font-semibold">{t("life_event.filters_title")}</h2>
        <p className="mt-1 text-sm text-muted">{t("life_event.filters_lead")}</p>
        <div className="mt-4 flex flex-wrap gap-2">
          {p.filters.categories.map((c) => {
            const on = categories.includes(c);
            return (
              <button key={c} type="button" aria-pressed={on} onClick={() => setCategories((cs) => (on ? cs.filter((x) => x !== c) : [...cs, c]))}
                className={cx("chip px-3 py-1.5 text-sm", on && "border-brand bg-brand text-on-brand")}>
                {cats.data?.find((x) => x.value === c)?.display ?? c}
              </button>
            );
          })}
        </div>
      </section>

      <div className="mt-8 flex flex-wrap justify-end gap-3">
        <button className="btn-ghost" onClick={() => navigate(-1)}>{t("common.back")}</button>
        <button className="btn-primary" onClick={confirm} data-testid="confirm-event">
          {t("life_event.confirm")} <ArrowRight aria-hidden className="h-4 w-4" />
        </button>
      </div>
      {profile && Object.keys(profile).length > 0 && <p className="hint mt-3 text-right">{t("life_event.merged_note")}</p>}
    </div>
  );
}
