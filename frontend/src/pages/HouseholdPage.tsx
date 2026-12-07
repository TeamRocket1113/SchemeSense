import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, Home, Plus, Trash2, UserRound } from "lucide-react";
import { useId } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { useFieldMap, useProfileSchema } from "../api/queries";
import type { Member, ProfileValue } from "../api/types";
import { CardSkeletons, Disclaimer, PageHeader } from "../components/Common";
import { FieldInput } from "../components/FieldInput";
import { isSet } from "../lib/format";
import { ease } from "../lib/motion";
import { householdStore, newMemberId, useStore } from "../state/store";

export const RELATIONS = ["self", "spouse", "child", "parent", "grandparent", "grandchild", "sibling", "parent_in_law", "child_in_law", "other_relative"];
export const MEMBER_FIELDS = [
  "age", "gender", "student_status", "education_level", "current_course_level", "occupation", "employment_status",
  "disability", "disability_percentage", "marital_status", "senior_citizen", "pregnant_or_lactating", "orphan_status",
];
const MAX_MEMBERS = 8;

export default function HouseholdPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const schema = useProfileSchema();
  const fields = useFieldMap();
  const [hh, setHh] = useStore(householdStore);
  if (!schema.data) return <CardSkeletons n={3} />;
  const shared = schema.data.filter((f) => f.is_shared_household);

  const setShared = (a: string, v: ProfileValue | undefined) => setHh({ ...hh, shared: { ...hh.shared, [a]: v } });
  const setMember = (id: string, patch: Partial<Member>) =>
    setHh({ ...hh, members: hh.members.map((m) => (m.member_id === id ? { ...m, ...patch } : m)) });
  const addMember = () => {
    if (hh.members.length >= MAX_MEMBERS) return;
    setHh({ ...hh, members: [...hh.members, { member_id: newMemberId(), label: t("household.member_n", { n: hh.members.length + 1 }), relation: null }] });
  };
  const removeMember = (id: string) => setHh({ ...hh, members: hh.members.filter((m) => m.member_id !== id) });
  const ready = isSet(hh.shared.state as ProfileValue) && hh.members.every((m) => m.label.trim());

  return (
    <div>
      <PageHeader title={t("household.title")} lead={t("household.lead")} />
      <Disclaimer className="mb-6">{t("disclaimers.household")}</Disclaimer>

      <section className="glass p-5 sm:p-6" aria-labelledby="shared-title" data-testid="household-shared">
        <h2 id="shared-title" className="flex items-center gap-2 text-xl font-semibold"><Home aria-hidden className="h-5 w-5 text-teal" />{t("household.shared_title")}</h2>
        <p className="mt-1 text-sm text-muted">{t("household.shared_lead")}</p>
        <div className="mt-5 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {shared.map((f) => (
            <div key={f.attribute} data-testid={`shared-${f.attribute}`}>
              <FieldInput field={f} value={hh.shared[f.attribute] as ProfileValue} onChange={(v) => setShared(f.attribute, v)} />
            </div>
          ))}
        </div>
      </section>

      <div className="mt-8 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="section-title">{t("household.members_title")}</h2>
          <p className="text-sm text-muted">{t("household.members_lead", { count: hh.members.length, max: MAX_MEMBERS })}</p>
        </div>
        <button className="btn-ghost" onClick={addMember} disabled={hh.members.length >= MAX_MEMBERS} data-testid="add-member">
          <Plus aria-hidden className="h-4 w-4" />{t("household.add_member")}
        </button>
      </div>

      <ul className="mt-4 grid gap-4 lg:grid-cols-2">
        <AnimatePresence initial={false}>
          {hh.members.map((m) => (
            <motion.li key={m.member_id} layout initial={{ opacity: 0, scale: 0.97 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.97 }} transition={{ duration: 0.25, ease }}
              className="card p-5" data-testid="member-card">
              <MemberCard m={m} onChange={(p) => setMember(m.member_id, p)} onRemove={hh.members.length > 1 ? () => removeMember(m.member_id) : undefined}
                fields={fields} sharedAttrs={shared.map((f) => f.attribute)} />
            </motion.li>
          ))}
        </AnimatePresence>
      </ul>

      <div className="mt-8 flex flex-wrap items-center justify-end gap-3">
        {!isSet(hh.shared.state as ProfileValue) && <p className="text-sm text-unknown">{t("household.state_required")}</p>}
        <button className="btn-primary" disabled={!ready} onClick={() => navigate("/household/results")} data-testid="household-results">
          {t("household.see_results")} <ArrowRight aria-hidden className="h-4 w-4" />
        </button>
      </div>
      <p className="mt-3 text-right text-xs text-muted">{t("disclaimers.privacy")}</p>
    </div>
  );
}

function MemberCard({ m, onChange, onRemove, fields, sharedAttrs }: {
  m: Member; onChange: (p: Partial<Member>) => void; onRemove?: () => void;
  fields: ReturnType<typeof useFieldMap>; sharedAttrs: string[];
}) {
  const { t } = useTranslation();
  const id = useId();
  const overrides = sharedAttrs.filter((a) => isSet(m[a] as ProfileValue));
  const visible = MEMBER_FIELDS.filter((a) => a !== "current_course_level" || m.student_status === true)
    .filter((a) => a !== "disability_percentage" || m.disability === true);
  return (
    <>
      <div className="flex flex-wrap items-end gap-3">
        <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand/10 text-brand"><UserRound aria-hidden className="h-5 w-5" /></span>
        <div className="min-w-[8rem] flex-1">
          <label htmlFor={`${id}-label`} className="label">{t("household.member_label")}</label>
          <input id={`${id}-label`} className="input" maxLength={40} value={m.label} onChange={(e) => onChange({ label: e.target.value })} data-testid="member-label" />
        </div>
        <div className="min-w-[8rem] flex-1">
          <label htmlFor={`${id}-rel`} className="label">{t("household.relation")}</label>
          <select id={`${id}-rel`} className="input" value={m.relation ?? ""} onChange={(e) => onChange({ relation: e.target.value || null })}>
            <option value="">{t("common.not_specified")}</option>
            {RELATIONS.map((r) => <option key={r} value={r}>{t(`relations.${r}`)}</option>)}
          </select>
        </div>
        {onRemove && (
          <button className="btn-ghost btn-sm" onClick={onRemove} aria-label={t("household.remove_member", { name: m.label })}>
            <Trash2 aria-hidden className="h-4 w-4" />
          </button>
        )}
      </div>
      <div className="mt-5 grid gap-5 sm:grid-cols-2">
        {visible.map((a) => fields[a] && (
          <div key={a} className={fields[a].input_type === "enum_list" ? "sm:col-span-2" : undefined} data-testid={`member-${a}`}>
            <FieldInput field={fields[a]} value={m[a] as ProfileValue} onChange={(v) => onChange({ [a]: v })} compact />
          </div>
        ))}
      </div>
      <details className="mt-5 rounded-xl border border-line p-3" open={overrides.length > 0}>
        <summary className="cursor-pointer text-sm font-semibold">{t("household.overrides", { count: overrides.length })}</summary>
        <p className="hint mt-1">{t("household.overrides_hint")}</p>
        <div className="mt-4 grid gap-5 sm:grid-cols-2">
          {sharedAttrs.map((a) => fields[a] && (
            <FieldInput key={a} field={fields[a]} value={m[a] as ProfileValue} onChange={(v) => onChange({ [a]: v })} />
          ))}
        </div>
      </details>
    </>
  );
}
