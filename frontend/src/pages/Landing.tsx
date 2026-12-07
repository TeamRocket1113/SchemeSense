import { motion } from "framer-motion";
import { ArrowRight, FileCheck2, ListChecks, MessageSquareQuote, Users, Wand2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { useLifeEvents } from "../api/queries";
import { Disclaimer, Skeleton } from "../components/Common";
import { lifeEventIcon } from "../features/lifeEventIcons";
import { listStagger, rise } from "../lib/motion";

export default function Landing() {
  const { t } = useTranslation();
  const events = useLifeEvents();

  const steps = [
    { icon: Users, k: "understand" },
    { icon: ListChecks, k: "decide" },
    { icon: MessageSquareQuote, k: "explain" },
    { icon: Wand2, k: "change" },
    { icon: FileCheck2, k: "prepare" },
  ];

  return (
    <div className="space-y-16">
      <section className="relative overflow-hidden rounded-[2rem] border border-line bg-surface/70 px-6 py-12 sm:px-12 sm:py-16">
        <div aria-hidden className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-marigold/25 blur-3xl" />
        <div aria-hidden className="pointer-events-none absolute -bottom-32 left-1/3 h-72 w-72 rounded-full bg-teal/20 blur-3xl" />
        <motion.div initial="hidden" animate="show" variants={listStagger} className="relative max-w-3xl">
          <motion.p variants={rise} className="chip mb-4 border-marigold/50 bg-marigold/15 text-marigold-ink">{t("landing.kicker")}</motion.p>
          <motion.h1 variants={rise} className="text-4xl font-semibold leading-[1.1] sm:text-5xl lg:text-6xl">
            {t("landing.title")}
          </motion.h1>
          <motion.p variants={rise} className="mt-5 max-w-2xl text-lg text-muted">{t("landing.lead")}</motion.p>
          <motion.div variants={rise} className="mt-8 flex flex-wrap gap-3">
            <Link to="/profile" className="btn-primary px-6 text-base" data-testid="cta-check">
              {t("landing.cta_check")} <ArrowRight aria-hidden className="h-4 w-4" />
            </Link>
            <Link to="/household" className="btn-ghost px-6 text-base" data-testid="cta-household">
              <Users aria-hidden className="h-4 w-4" /> {t("landing.cta_household")}
            </Link>
          </motion.div>
          <motion.p variants={rise} className="mt-4 text-sm text-muted">{t("disclaimers.privacy")}</motion.p>
        </motion.div>
      </section>

      <section aria-labelledby="events-title">
        <h2 id="events-title" className="section-title">{t("landing.events_title")}</h2>
        <p className="mt-1 text-muted">{t("landing.events_lead")}</p>
        <motion.ul initial="hidden" whileInView="show" viewport={{ once: true, margin: "-40px" }} variants={listStagger}
          className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {events.isLoading && Array.from({ length: 6 }, (_, i) => <li key={i}><Skeleton className="h-28" /></li>)}
          {events.data?.map((e) => {
            const Icon = lifeEventIcon(e.icon);
            return (
              <motion.li key={e.id} variants={rise}>
                <Link to={`/start/${e.id}`} data-testid={`event-${e.id}`}
                  className="group flex h-full gap-4 rounded-2xl border border-line bg-surface p-4 text-ink no-underline transition hover:-translate-y-0.5 hover:border-brand/50 hover:no-underline hover:shadow-glass">
                  <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-brand/10 text-brand">
                    <Icon aria-hidden className="h-5 w-5" />
                  </span>
                  <span>
                    <span className="block font-semibold">{t(`events.${e.id}.title`, { defaultValue: e.title })}</span>
                    <span className="mt-1 block text-sm text-muted">{t(`events.${e.id}.description`, { defaultValue: e.description })}</span>
                  </span>
                  <ArrowRight aria-hidden className="ml-auto h-4 w-4 shrink-0 self-center text-muted transition group-hover:translate-x-0.5 group-hover:text-brand" />
                </Link>
              </motion.li>
            );
          })}
        </motion.ul>
      </section>

      <section aria-labelledby="how-title">
        <h2 id="how-title" className="section-title">{t("landing.how_title")}</h2>
        <ol className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {steps.map((s, i) => (
            <li key={s.k} className="glass p-4">
              <span className="flex items-center gap-2 text-sm font-semibold text-teal">
                <s.icon aria-hidden className="h-4 w-4" /> {i + 1}
              </span>
              <p className="mt-2 font-semibold">{t(`landing.how.${s.k}.title`)}</p>
              <p className="mt-1 text-sm text-muted">{t(`landing.how.${s.k}.body`)}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="space-y-2">
        <Disclaimer>{t("disclaimers.data")}</Disclaimer>
        <Disclaimer>{t("disclaimers.results")}</Disclaimer>
      </section>
    </div>
  );
}
