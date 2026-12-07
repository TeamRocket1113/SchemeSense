import { useEffect, useId, useState } from "react";
import { useTranslation } from "react-i18next";
import type { ProfileField, ProfileValue } from "../api/types";
import { cx, formatINR } from "../lib/format";

const ACRE_TO_HECTARE = 0.404686; // same factor as the reference engine (PLAN D6)

type Props = {
  field: Pick<ProfileField, "attribute" | "label" | "question_text" | "input_type" | "unit" | "allowed_values" | "is_sensitive">;
  value: ProfileValue | undefined;
  onChange: (v: ProfileValue | undefined) => void;
  /** Show the full question instead of the short label. */
  asQuestion?: boolean;
  hideLabel?: boolean;
  compact?: boolean;
};

/**
 * One profile attribute. "Not sure" / empty always means *missing* (UNKNOWN), never a default.
 * List attributes distinguish "none of these" ([]) from "not answered" (missing).
 */
export function FieldInput({ field, value, onChange, asQuestion, hideLabel, compact }: Props) {
  const { t } = useTranslation();
  const id = useId();
  const labelText = asQuestion ? field.question_text : t(`fields.${field.attribute}`, { defaultValue: field.label });
  const labelEl = !hideLabel && (
    <span className="label" id={`${id}-label`}>
      {labelText}
      {field.is_sensitive && <span className="ml-2 align-middle text-[11px] font-medium text-muted">({t("profile.sensitive")})</span>}
    </span>
  );

  if (field.input_type === "boolean") {
    const opts: { v: boolean | undefined; k: string }[] = [{ v: true, k: "common.yes" }, { v: false, k: "common.no" }, { v: undefined, k: "common.not_sure" }];
    return (
      <fieldset aria-labelledby={`${id}-label`}>
        {labelEl}
        <div className="flex flex-wrap gap-2">
          {opts.map((o) => {
            const checked = value === o.v || (o.v === undefined && (value === undefined || value === null));
            return (
              <label key={o.k} className={cx("chip cursor-pointer px-3 py-1.5 text-sm", checked && "border-brand bg-brand text-on-brand")}>
                <input type="radio" className="sr-only" name={id} checked={checked} onChange={() => onChange(o.v)} />
                {t(o.k)}
              </label>
            );
          })}
        </div>
      </fieldset>
    );
  }

  if (field.input_type === "enum") {
    if (field.allowed_values.length <= 4) {
      return (
        <fieldset aria-labelledby={`${id}-label`}>
          {labelEl}
          <div className="flex flex-wrap gap-2">
            {[...field.allowed_values, { value: "", label: t("common.not_sure") }].map((o) => {
              const checked = (value ?? "") === o.value;
              return (
                <label key={o.value || "unset"} className={cx("chip cursor-pointer px-3 py-1.5 text-sm", checked && "border-brand bg-brand text-on-brand")}>
                  <input type="radio" className="sr-only" name={id} checked={checked} onChange={() => onChange(o.value || undefined)} />
                  {o.value ? t(`values.${o.value}`, { defaultValue: o.label }) : o.label}
                </label>
              );
            })}
          </div>
        </fieldset>
      );
    }
    return (
      <div>
        {!hideLabel && <label htmlFor={id} className="label">{labelText}</label>}
        <select id={id} className="input" value={(value as string) ?? ""} aria-label={hideLabel ? labelText : undefined}
          onChange={(e) => onChange(e.target.value || undefined)}>
          <option value="">{t("common.not_specified")}</option>
          {field.allowed_values.map((o) => (
            <option key={o.value} value={o.value}>{t(`values.${o.value}`, { defaultValue: o.label })}</option>
          ))}
        </select>
      </div>
    );
  }

  if (field.input_type === "enum_list") {
    const list = Array.isArray(value) ? value : undefined;
    const toggle = (v: string) => {
      const cur = list ?? [];
      onChange(cur.includes(v) ? cur.filter((x) => x !== v) : [...cur, v]);
    };
    return (
      <fieldset aria-labelledby={`${id}-label`}>
        {labelEl}
        <div className={cx("flex flex-wrap gap-2", compact && "max-h-40 overflow-y-auto")}>
          {field.allowed_values.map((o) => {
            const checked = !!list?.includes(o.value);
            return (
              <label key={o.value} className={cx("chip cursor-pointer px-3 py-1.5 text-sm", checked && "border-brand bg-brand text-on-brand")}>
                <input type="checkbox" className="sr-only" checked={checked} onChange={() => toggle(o.value)} />
                {t(`values.${o.value}`, { defaultValue: o.label })}
              </label>
            );
          })}
        </div>
        <div className="mt-2 flex flex-wrap gap-2 text-xs">
          <button type="button" className={cx("chip", list && list.length === 0 && "border-brand bg-brand text-on-brand")} aria-pressed={!!list && list.length === 0} onClick={() => onChange([])}>
            {t("profile.none_of_these")}
          </button>
          <button type="button" className={cx("chip", list === undefined && "border-brand bg-brand text-on-brand")} aria-pressed={list === undefined} onClick={() => onChange(undefined)}>
            {t("common.not_answered")}
          </button>
        </div>
      </fieldset>
    );
  }

  return <NumberField id={id} field={field} value={value} onChange={onChange} labelText={labelText} hideLabel={hideLabel} sensitive={field.is_sensitive} />;
}

function NumberField({ id, field, value, onChange, labelText, hideLabel, sensitive }: {
  id: string; field: Props["field"]; value: ProfileValue | undefined; onChange: Props["onChange"]; labelText: string; hideLabel?: boolean; sensitive: boolean;
}) {
  const { t } = useTranslation();
  const isLand = field.unit === "hectare";
  const [unit, setUnit] = useState<"hectare" | "acre">("hectare");
  const stored = typeof value === "number" ? value : undefined;
  const [text, setText] = useState(stored !== undefined ? String(stored) : "");
  // Follow external changes (life events, what-if "apply", follow-up answers).
  useEffect(() => {
    const parsed = text.trim() === "" ? undefined : Number(text);
    const asStored = parsed !== undefined && isLand && unit === "acre" ? +(parsed * ACRE_TO_HECTARE).toFixed(4) : parsed;
    if (asStored !== stored) setText(stored !== undefined ? String(isLand && unit === "acre" ? +(stored / ACRE_TO_HECTARE).toFixed(3) : stored) : "");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stored]);
  const shown = text;

  const commit = (raw: string, u = unit) => {
    setText(raw);
    if (raw.trim() === "") return onChange(undefined);
    const n = Number(raw);
    if (!Number.isFinite(n) || n < 0) return;
    onChange(isLand && u === "acre" ? +(n * ACRE_TO_HECTARE).toFixed(4) : n);
  };
  const unitHint: Record<string, string> = { INR: "₹", percent: "%", years: t("units.years"), points_out_of_10: "/10" };

  return (
    <div>
      {!hideLabel && <label htmlFor={id} className="label">{labelText}{sensitive && <span className="ml-2 text-[11px] font-medium text-muted">({t("profile.sensitive")})</span>}</label>}
      <div className="flex gap-2">
        <div className="relative flex-1">
          {field.unit === "INR" && <span aria-hidden className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted">₹</span>}
          <input
            id={id} type="number" inputMode="decimal" min={0} step="any" className={cx("input", field.unit === "INR" && "pl-7")}
            value={shown} onChange={(e) => commit(e.target.value)} aria-label={hideLabel ? labelText : undefined}
            aria-describedby={`${id}-hint`} placeholder={t("common.not_specified")}
          />
        </div>
        {isLand ? (
          <select aria-label={t("units.unit")} className="input w-28" value={unit}
            onChange={(e) => { const u = e.target.value as "hectare" | "acre"; setUnit(u); commit(text, u); }}>
            <option value="hectare">{t("units.hectare")}</option>
            <option value="acre">{t("units.acre")}</option>
          </select>
        ) : field.unit && field.unit !== "INR" ? (
          <span className="self-center text-sm text-muted">{unitHint[field.unit] ?? field.unit}</span>
        ) : null}
      </div>
      <p id={`${id}-hint`} className="hint mt-1 min-h-[1rem]">
        {field.unit === "INR" && stored !== undefined ? formatINR(stored) : null}
        {isLand && unit === "acre" && stored !== undefined ? t("units.stored_as_hectare", { value: stored }) : null}
      </p>
    </div>
  );
}
