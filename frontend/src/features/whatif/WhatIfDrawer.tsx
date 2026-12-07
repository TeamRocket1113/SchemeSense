import { useMutation, useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, Play, RotateCcw, Sparkles } from "lucide-react";
import { useEffect, useId, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { api, cleanProfile } from "../../api/client";
import { useFieldMap, useProfileSchema } from "../../api/queries";
import type { ProfileValue, Suggestion, WhatIfResponse } from "../../api/types";
import { StatusBadge, TriBadge } from "../../components/Badges";
import { Disclaimer, ErrorNote, FixedTag, Skeleton } from "../../components/Common";
import { Drawer } from "../../components/Drawer";
import { FieldInput } from "../../components/FieldInput";
import { listStagger, rise } from "../../lib/motion";
import { profileStore, useStore } from "../../state/store";

/**
 * What-if (C2, rule 8): substitute a value, re-run the engine, show before → after.
 * Informational only; the profile itself is never changed from here.
 */
export default function WhatIfDrawer({
  open, onClose, initial, focusSchemeId,
}: { open: boolean; onClose: () => void; initial?: { attribute: string; value: unknown }; focusSchemeId?: string }) {
  const { t } = useTranslation();
  const [profile] = useStore(profileStore);
  const schema = useProfileSchema();
  const fields = useFieldMap();
  const selectId = useId();
  const [attribute, setAttribute] = useState<string>(initial?.attribute ?? "annual_family_income");
  const [value, setValue] = useState<ProfileValue | undefined>(initial?.value as ProfileValue | undefined);

  const suggestions = useQuery({
    queryKey: ["suggestions", cleanProfile(profile)],
    queryFn: () => api.suggestions(profile),
    enabled: open,
    staleTime: 60_000,
  });
  const run = useMutation({ mutationFn: (changes: Record<string, unknown>) => api.whatIf(profile, changes) });

  useEffect(() => {
    if (initial && open) {
      setAttribute(initial.attribute);
      setValue(initial.value as ProfileValue);
      run.mutate({ [initial.attribute]: initial.value });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initial?.attribute, initial?.value]);

  const sorted = useMemo(() => [...(schema.data ?? [])].sort((a, b) => Number(a.is_fixed) - Number(b.is_fixed)), [schema.data]);
  const field = fields[attribute];
  const tryValue = (s: Suggestion) => { setAttribute(s.attribute); setValue(s.value as ProfileValue); run.mutate({ [s.attribute]: s.value }); };

  return (
    <Drawer open={open} onClose={onClose} title={<span className="flex items-center gap-2"><Sparkles aria-hidden className="h-5 w-5 text-marigold-ink" />{t("whatif.title")}</span>} width="max-w-2xl" testId="whatif-drawer">
      <div className="sticky -top-4 z-10 -mx-5 -mt-4 bg-surface px-5 pb-3 pt-4">
        <Disclaimer tone="warn"><span data-testid="whatif-disclaimer">{t("disclaimers.what_if")}</span></Disclaimer>
      </div>

      <section className="mt-2" aria-labelledby="wi-custom">
        <h3 id="wi-custom" className="text-base font-semibold">{t("whatif.custom_title")}</h3>
        <form className="mt-3 space-y-3 rounded-2xl border border-line p-4"
          onSubmit={(e) => { e.preventDefault(); run.mutate({ [attribute]: value ?? null }); }}>
          <div>
            <label htmlFor={selectId} className="label">{t("whatif.attribute")}</label>
            <select id={selectId} className="input" value={attribute} onChange={(e) => { setAttribute(e.target.value); setValue(undefined); }} data-testid="whatif-attribute">
              {sorted.map((f) => (
                <option key={f.attribute} value={f.attribute}>
                  {t(`fields.${f.attribute}`, { defaultValue: f.label })}{f.is_fixed ? ` — ${t("whatif.fixed")}` : ""}
                </option>
              ))}
            </select>
            {field?.is_fixed && <p className="mt-2 flex items-center gap-2 text-xs text-muted"><FixedTag />{t("whatif.fixed_hint")}</p>}
          </div>
          {field && (
            <FieldInput key={attribute} field={field} value={value} onChange={setValue} />
          )}
          <p className="hint">{t("whatif.current", { value: profile[attribute] === undefined ? t("common.not_answered") : String(Array.isArray(profile[attribute]) ? (profile[attribute] as string[]).join(", ") : profile[attribute]) })}</p>
          <button className="btn-primary" type="submit" disabled={run.isPending} data-testid="whatif-run">
            <Play aria-hidden className="h-4 w-4" />{t("whatif.run")}
          </button>
        </form>
      </section>

      <AnimatePresence mode="wait">
        {run.isPending && <motion.div key="p" className="mt-6 space-y-2"><Skeleton className="h-16" /><Skeleton className="h-16" /></motion.div>}
        {run.isError && <motion.div key="e" className="mt-6"><ErrorNote error={run.error} /></motion.div>}
        {run.data && !run.isPending && <WhatIfResult key={JSON.stringify(run.data.changes_applied)} data={run.data} focusSchemeId={focusSchemeId} onReset={() => run.reset()} />}
      </AnimatePresence>

      <section className="mt-8" aria-labelledby="wi-sugg">
        <h3 id="wi-sugg" className="text-base font-semibold">{t("whatif.suggestions_title")}</h3>
        <p className="hint mt-1">{t("whatif.suggestions_lead")}</p>
        {suggestions.isLoading && <div className="mt-3 space-y-2"><Skeleton className="h-14" /><Skeleton className="h-14" /></div>}
        {suggestions.data && suggestions.data.changeable.length === 0 && suggestions.data.fixed.length === 0 && (
          <p className="mt-3 text-sm text-muted">{t("whatif.no_suggestions")}</p>
        )}
        <ul className="mt-3 space-y-2">
          {suggestions.data?.changeable.map((s) => <SuggestionRow key={`${s.attribute}:${String(s.value)}`} s={s} onTry={() => tryValue(s)} />)}
        </ul>
        {suggestions.data && suggestions.data.fixed.length > 0 && (
          <>
            <h4 className="mt-6 flex items-center gap-2 text-sm font-semibold">{t("whatif.fixed_title")} <FixedTag /></h4>
            <p className="hint mt-1">{t("whatif.fixed_lead")}</p>
            <ul className="mt-3 space-y-2">
              {suggestions.data.fixed.map((s) => <SuggestionRow key={`${s.attribute}:${String(s.value)}`} s={s} onTry={() => tryValue(s)} />)}
            </ul>
          </>
        )}
      </section>
    </Drawer>
  );
}

function SuggestionRow({ s, onTry }: { s: Suggestion; onTry: () => void }) {
  const { t } = useTranslation();
  return (
    <li className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-raised/40 p-3" data-testid="whatif-suggestion">
      <p className="min-w-0 flex-1 text-sm">{s.sentence}{s.note && <span className="mt-1 block text-xs text-muted">{s.note}</span>}</p>
      <button className="btn-ghost btn-sm" onClick={onTry}>{t("whatif.try")}<ArrowRight aria-hidden className="h-3.5 w-3.5" /></button>
    </li>
  );
}

function WhatIfResult({ data, focusSchemeId, onReset }: { data: WhatIfResponse; focusSchemeId?: string; onReset: () => void }) {
  const { t } = useTranslation();
  const changes = [...data.scheme_changes].sort((a, b) => Number(b.scheme_id === focusSchemeId) - Number(a.scheme_id === focusSchemeId));
  return (
    <motion.section initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="mt-6 space-y-4" aria-live="polite" data-testid="whatif-result">
      <div className="rounded-2xl border border-brand/40 bg-brand/5 p-4">
        {data.changes_applied.map((c) => (
          <p key={c.attribute} className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-semibold">{c.attribute_label}:</span>
            <span className="text-muted line-through decoration-1">{c.from_text ?? t("common.not_answered")}</span>
            <ArrowRight aria-hidden className="h-4 w-4" /><span className="sr-only">{t("whatif.becomes")}</span>
            <span className="font-semibold">{c.to_text ?? t("common.not_answered")}</span>
            {c.is_fixed_attribute && <FixedTag />}
          </p>
        ))}
        <dl className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
          {([["no_longer_failing", data.summary.no_longer_failing], ["to_likely", data.summary.to_likely], ["to_possibly", data.summary.to_possibly], ["newly_failing", data.summary.newly_failing]] as const).map(([k, n]) => (
            <div key={k} className="rounded-xl bg-surface p-2 text-center">
              <dt className="text-xs text-muted">{t(`whatif.summary.${k}`)}</dt>
              <dd className="text-xl font-bold tabular-nums">{n}</dd>
            </div>
          ))}
        </dl>
        <button className="btn-ghost btn-sm mt-3" onClick={onReset}><RotateCcw aria-hidden className="h-3.5 w-3.5" />{t("whatif.reset")}</button>
      </div>

      {changes.length === 0 ? (
        <p className="text-sm text-muted">{t("whatif.no_change", { count: data.evaluated_count })}</p>
      ) : (
        <motion.ul initial="hidden" animate="show" variants={listStagger} className="space-y-2">
          {changes.slice(0, 40).map((c) => (
            <motion.li key={c.scheme_id} variants={rise} className="rounded-xl border border-line p-3" data-testid="whatif-change">
              <Link to={`/schemes/${c.scheme_id}?tab=eligibility`} className="font-semibold text-ink">{c.scheme_name}</Link>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <motion.span initial={{ opacity: 1 }} animate={{ opacity: 0.55 }} transition={{ delay: 0.35, duration: 0.4 }}>
                  <StatusBadge status={c.before} short />
                </motion.span>
                <motion.span initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.35, duration: 0.3 }} aria-hidden>
                  <ArrowRight className="h-4 w-4" />
                </motion.span>
                <span className="sr-only">{t("whatif.becomes")}</span>
                <motion.span initial={{ opacity: 0, scale: 0.85 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.5, type: "spring", stiffness: 300, damping: 18 }}>
                  <StatusBadge status={c.after} short />
                </motion.span>
              </div>
              <ul className="mt-2 space-y-1">
                {c.flipped_conditions.slice(0, 3).map((f) => (
                  <li key={f.condition_id} className="flex flex-wrap items-center gap-1.5 text-xs text-muted">
                    <TriBadge result={f.before} /> <ArrowRight aria-hidden className="h-3 w-3" /> <TriBadge result={f.after} />
                    <span>{f.attribute_label}: {f.requirement_text}</span>
                  </li>
                ))}
              </ul>
            </motion.li>
          ))}
        </motion.ul>
      )}
      {changes.length > 40 && <p className="text-xs text-muted">{t("whatif.more_changes", { count: changes.length - 40 })}</p>}
    </motion.section>
  );
}
