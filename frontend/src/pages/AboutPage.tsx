import { Cpu, Database, Lock, ShieldAlert, Sparkles, Users } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Disclaimer, PageHeader } from "../components/Common";

export default function AboutPage() {
  const { t } = useTranslation();
  const sections = [
    { icon: Sparkles, k: "purpose" },
    { icon: Cpu, k: "decisions" },
    { icon: Database, k: "data" },
    { icon: ShieldAlert, k: "verification" },
    { icon: Lock, k: "privacy" },
  ];
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={t("about.title")} lead={t("about.lead")} />
      <div className="space-y-4">
        {sections.map((s) => (
          <section key={s.k} className="card p-5 sm:p-6" aria-labelledby={`about-${s.k}`}>
            <h2 id={`about-${s.k}`} className="flex items-center gap-2 text-xl font-semibold"><s.icon aria-hidden className="h-5 w-5 text-teal" />{t(`about.${s.k}.title`)}</h2>
            <p className="mt-2 leading-relaxed text-muted">{t(`about.${s.k}.body`)}</p>
          </section>
        ))}
        <section className="card p-5 sm:p-6" aria-labelledby="about-disclaimers">
          <h2 id="about-disclaimers" className="text-xl font-semibold">{t("about.disclaimers_title")}</h2>
          <div className="mt-3 space-y-2">
            {["footer", "data", "results", "chat", "what_if", "benefit_estimate", "household", "privacy"].map((k) => (
              <Disclaimer key={k}>{t(`disclaimers.${k}`)}</Disclaimer>
            ))}
          </div>
        </section>
        <section className="glass p-5 sm:p-6" aria-labelledby="about-credits">
          <h2 id="about-credits" className="flex items-center gap-2 text-xl font-semibold"><Users aria-hidden className="h-5 w-5 text-marigold-ink" />{t("about.credits_title")}</h2>
          <p className="mt-2 font-medium">{t("credits")}</p>
          <p className="mt-1 text-sm text-muted">{t("about.credits_body")}</p>
        </section>
      </div>
    </div>
  );
}
