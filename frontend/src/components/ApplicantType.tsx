import { useId } from "react";
import { useTranslation } from "react-i18next";

export const APPLICANT_TYPES = ["individual", "business", "organisation", "institution", "group", "government", "community"] as const;

/** "Applying as" selector (PLAN D10). Default individual. */
export function ApplicantTypeSelect({ value, onChange }: { value: string | undefined; onChange: (v: string) => void }) {
  const { t } = useTranslation();
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="label">{t("profile.applying_as")}</label>
      <select id={id} className="input" value={value ?? "individual"} onChange={(e) => onChange(e.target.value)} data-testid="applicant-type">
        {APPLICANT_TYPES.map((a) => <option key={a} value={a}>{t(`applicant.${a}`)}</option>)}
      </select>
    </div>
  );
}
