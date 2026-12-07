import type { Variants } from "framer-motion";

// Shared motion. <MotionConfig reducedMotion="user"> in App turns transforms off for users who
// prefer reduced motion; opacity changes stay so state changes are still perceivable.
export const ease: [number, number, number, number] = [0.22, 1, 0.36, 1];

export const listStagger: Variants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.045, delayChildren: 0.02 } },
};

export const rise: Variants = {
  hidden: { opacity: 0, y: 10 },
  show: { opacity: 1, y: 0, transition: { duration: 0.32, ease } },
};

export const rowReveal: Variants = {
  hidden: { opacity: 0, x: -8 },
  show: { opacity: 1, x: 0, transition: { duration: 0.26, ease } },
};

export const fade: Variants = {
  hidden: { opacity: 0 },
  show: { opacity: 1, transition: { duration: 0.2 } },
};
