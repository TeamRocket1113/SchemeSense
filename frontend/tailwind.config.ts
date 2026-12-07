import type { Config } from "tailwindcss";

// Colours are CSS variables (src/styles/index.css) so light and dark themes swap in one place.
const v = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: ["class", '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        bg: v("bg"),
        surface: v("surface"),
        raised: v("raised"),
        ink: v("ink"),
        muted: v("muted"),
        line: v("line"),
        brand: v("brand"),
        "brand-strong": v("brand-strong"),
        teal: v("teal"),
        marigold: v("marigold"),
        "marigold-ink": v("marigold-ink"),
        pass: v("pass"),
        fail: v("fail"),
        unknown: v("unknown"),
        "on-brand": v("on-brand"),
      },
      fontFamily: {
        display: ['"Fraunces Variable"', "Georgia", "serif"],
        sans: ['"Public Sans Variable"', '"Noto Sans Devanagari"', '"Noto Sans Tamil"', "system-ui", "sans-serif"],
      },
      borderRadius: { xl: "0.9rem", "2xl": "1.25rem" },
      boxShadow: {
        glass: "0 1px 0 0 rgb(255 255 255 / 0.06) inset, 0 8px 30px -12px rgb(15 23 42 / 0.25)",
      },
      maxWidth: { content: "72rem" },
    },
  },
  plugins: [],
} satisfies Config;
