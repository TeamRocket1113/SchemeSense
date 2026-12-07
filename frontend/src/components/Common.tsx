import { AlertTriangle, ExternalLink, Info, Lock, Send } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { cx } from "../lib/format";

export function Disclaimer({ children, tone = "info", className }: { children: ReactNode; tone?: "info" | "warn"; className?: string }) {
  const Icon = tone === "warn" ? AlertTriangle : Info;
  return (
    <p
      className={cx(
        "flex gap-2 rounded-xl border px-3 py-2 text-xs leading-relaxed",
        tone === "warn" ? "border-marigold/50 bg-marigold/10 text-ink" : "border-line bg-raised/70 text-muted",
        className,
      )}
    >
      <Icon aria-hidden className={cx("mt-0.5 h-4 w-4 shrink-0", tone === "warn" ? "text-marigold-ink" : "text-teal")} />
      <span>{children}</span>
    </p>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cx("skeleton", className)} />;
}

export function CardSkeletons({ n = 4 }: { n?: number }) {
  const { t } = useTranslation();
  return (
    <div role="status" aria-label={t("common.loading")} className="grid gap-3">
      {Array.from({ length: n }, (_, i) => (
        <div key={i} className="card p-4">
          <Skeleton className="h-5 w-2/3" />
          <Skeleton className="mt-3 h-4 w-1/3" />
          <Skeleton className="mt-4 h-4 w-full" />
        </div>
      ))}
    </div>
  );
}

export function ErrorNote({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { t } = useTranslation();
  return (
    <div role="alert" className="card flex flex-wrap items-center gap-3 border-fail/40 p-4 text-sm">
      <AlertTriangle aria-hidden className="h-5 w-5 text-fail" />
      <span>{t("common.error")}</span>
      {import.meta.env.DEV && error instanceof Error && <code className="text-xs text-muted">{error.message}</code>}
      {onRetry && (
        <button className="btn-ghost btn-sm" onClick={onRetry}>
          {t("common.retry")}
        </button>
      )}
    </div>
  );
}

/** Apply uses schemes.apply_url only; otherwise "Official page" with official_info_url (rule 11). */
export function SchemeLinks({ applyUrl, officialUrl, size = "sm" }: { applyUrl: string | null; officialUrl: string | null; size?: "sm" | "md" }) {
  const { t } = useTranslation();
  const sm = size === "sm" ? "btn-sm" : "";
  return (
    <>
      {applyUrl ? (
        <a className={cx("btn-primary", sm)} href={applyUrl} target="_blank" rel="noopener noreferrer">
          <Send aria-hidden className="h-4 w-4" />
          {t("links.apply")}
          <span className="sr-only">{t("common.opens_new_tab")}</span>
        </a>
      ) : officialUrl ? (
        <a className={cx("btn-ghost", sm)} href={officialUrl} target="_blank" rel="noopener noreferrer">
          <ExternalLink aria-hidden className="h-4 w-4" />
          {t("links.official")}
          <span className="sr-only">{t("common.opens_new_tab")}</span>
        </a>
      ) : null}
      {applyUrl && officialUrl && (
        <a className={cx("btn-ghost", sm)} href={officialUrl} target="_blank" rel="noopener noreferrer">
          <ExternalLink aria-hidden className="h-4 w-4" />
          {t("links.official")}
          <span className="sr-only">{t("common.opens_new_tab")}</span>
        </a>
      )}
    </>
  );
}

export function FixedTag() {
  const { t } = useTranslation();
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-line bg-raised px-2 py-0.5 text-[11px] font-semibold text-muted" title={t("whatif.fixed_hint")}>
      <Lock aria-hidden className="h-3 w-3" />
      {t("whatif.fixed")}
    </span>
  );
}

export function ProgressRing({ value, total, label }: { value: number; total: number; label: string }) {
  const pct = total ? value / total : 0;
  const r = 26;
  const c = 2 * Math.PI * r;
  return (
    <div className="relative inline-grid h-16 w-16 place-items-center" role="img" aria-label={label}>
      <svg viewBox="0 0 64 64" className="absolute inset-0 -rotate-90" aria-hidden>
        <circle cx="32" cy="32" r={r} fill="none" strokeWidth="7" className="stroke-raised" />
        <circle
          cx="32" cy="32" r={r} fill="none" strokeWidth="7" strokeLinecap="round"
          className="stroke-teal transition-[stroke-dashoffset] duration-500"
          strokeDasharray={c} strokeDashoffset={c * (1 - pct)}
        />
      </svg>
      <span className="text-sm font-bold">{Math.round(pct * 100)}%</span>
    </div>
  );
}

export function PageHeader({ title, lead, children }: { title: string; lead?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="max-w-2xl">
        <h1 className="text-3xl font-semibold sm:text-4xl">{title}</h1>
        {lead && <p className="mt-2 text-muted">{lead}</p>}
      </div>
      {children && <div className="flex flex-wrap gap-2">{children}</div>}
    </header>
  );
}
