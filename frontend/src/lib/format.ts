import type { ProfileField, ProfileValue } from "../api/types";

/** Indian digit grouping for a value the user typed (scheme figures come pre-formatted from the API). */
export function formatINR(n: number): string {
  return "₹" + n.toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

/** Display a profile value the user entered, using the schema's labels. */
export function formatProfileValue(field: ProfileField | undefined, v: unknown, none: string, yes: string, no: string,
  hectareShort = "ha"): string {
  if (v === undefined || v === null || v === "") return "—";
  if (typeof v === "boolean") return v ? yes : no;
  const label = (x: unknown) => field?.allowed_values.find((a) => a.value === x)?.label ?? String(x);
  if (Array.isArray(v)) return v.length === 0 ? none : v.map(label).join(", ");
  if (typeof v === "number") {
    if (field?.unit === "INR") return formatINR(v);
    if (field?.unit === "percent") return `${v}%`;
    if (field?.unit === "years") return `${v}`;
    if (field?.unit === "hectare") return `${v} ${hectareShort}`;
    return String(v);
  }
  return label(v);
}

export const isSet = (v: ProfileValue | Record<string, boolean> | undefined) =>
  v !== undefined && v !== null && v !== "";

export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}
