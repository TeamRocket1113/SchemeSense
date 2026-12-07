import { CheckCircle2, HelpCircle, MinusCircle, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";
import { useTranslation } from "react-i18next";
import type { Status, Tri } from "../api/types";
import { cx } from "../lib/format";

// Status is never shown by colour alone: every badge has an icon and text (CLAUDE.md section 7).

const STATUS_STYLE: Record<Status, { icon: typeof CheckCircle2; cls: string; key: string }> = {
  ELIGIBLE: { icon: CheckCircle2, cls: "text-pass border-pass/40 bg-pass/10", key: "status.eligible" },
  LIKELY_ELIGIBLE_VERIFICATION_REQUIRED: { icon: CheckCircle2, cls: "text-pass border-pass/40 bg-pass/10", key: "status.likely" },
  POSSIBLY_ELIGIBLE: { icon: HelpCircle, cls: "text-unknown border-unknown/40 bg-unknown/10", key: "status.possibly" },
  NOT_ELIGIBLE: { icon: XCircle, cls: "text-fail border-fail/40 bg-fail/10", key: "status.not" },
  NOT_APPLICABLE: { icon: MinusCircle, cls: "text-muted border-line bg-raised", key: "status.na" },
};

export function StatusBadge({ status, className, short }: { status: Status; className?: string; short?: boolean }) {
  const { t } = useTranslation();
  const s = STATUS_STYLE[status];
  const Icon = s.icon;
  return (
    <span className={cx("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold", s.cls, className)}>
      <Icon aria-hidden className="h-4 w-4 shrink-0" />
      <span>{t(short ? `${s.key}_short` : s.key)}</span>
    </span>
  );
}

const TRI_STYLE: Record<Tri, { glyph: string; cls: string; key: string }> = {
  PASS: { glyph: "✓", cls: "text-pass bg-pass/10 border-pass/40", key: "tri.pass" },
  FAIL: { glyph: "✕", cls: "text-fail bg-fail/10 border-fail/40", key: "tri.fail" },
  UNKNOWN: { glyph: "?", cls: "text-unknown bg-unknown/10 border-unknown/40", key: "tri.unknown" },
};

export function TriBadge({ result, className }: { result: Tri; className?: string }) {
  const { t } = useTranslation();
  const s = TRI_STYLE[result];
  return (
    <span className={cx("inline-flex items-center gap-1 whitespace-nowrap rounded-md border px-2 py-0.5 text-xs font-bold", s.cls, className)}>
      <span aria-hidden>{s.glyph}</span>
      <span>{t(s.key)}</span>
    </span>
  );
}

export function VerificationBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  const verified = status === "VERIFIED";
  const Icon = verified ? ShieldCheck : ShieldAlert;
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold",
        verified ? "border-teal/40 text-teal" : "border-line text-muted",
      )}
      title={t(verified ? "verification.verified_hint" : "verification.unverified_hint")}
    >
      <Icon aria-hidden className="h-3.5 w-3.5" />
      {t(verified ? "verification.verified" : "verification.unverified")}
    </span>
  );
}

export function ConfidenceMeter({ value }: { value: number }) {
  const { t } = useTranslation();
  const pct = Math.round(value * 100);
  return (
    <span className="inline-flex items-center gap-2 text-xs text-muted">
      <span>{t("breakdown.confidence")}</span>
      <span className="relative h-1.5 w-16 overflow-hidden rounded-full bg-raised" aria-hidden>
        <span className="absolute inset-y-0 left-0 rounded-full bg-teal" style={{ width: `${pct}%` }} />
      </span>
      <span className="font-semibold text-ink">{pct}%</span>
    </span>
  );
}
