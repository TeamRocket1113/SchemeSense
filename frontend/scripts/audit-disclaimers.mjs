// Disclaimer, credit and claim audit (CLAUDE.md sections 7 and 8).
//   node scripts/audit-disclaimers.mjs
// Fails when:
// - a page or panel no longer renders the section-8 disclaimer it must show (table below);
// - the credit line is rendered anywhere except the footer (Layout) and the About page;
// - the About page does not list every section-8 disclaimer;
// - any UI string (en/hi/ta) or source file compares SchemeSense with myScheme as better/faster;
// - any UI string or source file carries a "Powered by"/"Built with" style attribution.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const src = (p) => fs.readFileSync(path.join(root, "src", p), "utf8");

// Where each section-8 disclaimer must appear (file -> disclaimer keys rendered there).
const REQUIRED = {
  "components/Layout.tsx": ["footer", "data_short"],                 // every page: footer
  "pages/AboutPage.tsx": ["footer", "data", "results", "chat", "what_if", "benefit_estimate", "household", "privacy"],
  "pages/Landing.tsx": ["data", "results", "privacy"],
  "pages/ProfilePage.tsx": ["results", "privacy"],
  "pages/ResultsPage.tsx": ["results", "data"],
  "pages/SchemePage.tsx": ["data"],
  "features/breakdown/Breakdown.tsx": ["results"],                   // scheme eligibility tab
  "features/whatif/WhatIfDrawer.tsx": ["what_if"],
  "features/chat/ChatSheet.tsx": ["chat"],
  "features/scholarships/ScholarshipPanel.tsx": ["benefit_estimate", "scholarship_combination"],
  "pages/ChecklistPage.tsx": ["privacy", "data"],
  "pages/HouseholdPage.tsx": ["household", "privacy"],
  "pages/HouseholdResultsPage.tsx": ["household", "results"],
  "pages/HouseholdChecklistPage.tsx": ["household", "privacy"],
};
const CREDIT_FILES = new Set(["components/Layout.tsx", "pages/AboutPage.tsx"]);

const problems = [];
for (const [file, keys] of Object.entries(REQUIRED)) {
  const s = src(file);
  for (const k of keys) {
    const direct = s.includes(`disclaimers.${k}`);
    const listed = file === "pages/AboutPage.tsx" && new RegExp(`["']${k}["']`).test(s) && s.includes("disclaimers.${k}");
    if (!direct && !listed) problems.push(`${file}: does not render disclaimers.${k}`);
  }
}

const files = [];
const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).forEach((e) => {
  const p = path.join(d, e.name);
  if (e.isDirectory()) walk(p); else if (/\.(tsx?|css|html)$/.test(e.name)) files.push(p);
});
walk(path.join(root, "src"));
files.push(path.join(root, "index.html"));

const COMPARATIVE = /\b(better|faster|quicker|smarter|more accurate|superior|outperforms?)\b[^.\n]{0,60}\bmy\s?scheme\b|\bmy\s?scheme\b[^.\n]{0,60}\b(slower|worse|less accurate|inferior)\b/i;
const ATTRIBUTION = /\b(powered by|built with|made with|generated (by|with))\b/i;

for (const f of files) {
  const rel = path.relative(path.join(root, "src"), f).replaceAll("\\", "/");
  const s = fs.readFileSync(f, "utf8");
  if (/t\(\s*["']credits["']/.test(s) && !CREDIT_FILES.has(rel)) problems.push(`${rel}: renders the credit line`);
  if (/Nisha|Sai Vishal/.test(s)) problems.push(`${rel}: author names hard-coded (use the credits/footer strings)`);
  if (COMPARATIVE.test(s)) problems.push(`${rel}: comparative claim about myScheme`);
  if (ATTRIBUTION.test(s)) problems.push(`${rel}: attribution text`);
}

const flat = (o, p = "") =>
  Object.entries(o).flatMap(([k, v]) => (v && typeof v === "object" ? flat(v, `${p}${k}.`) : [[`${p}${k}`, v]]));
for (const lang of ["en", "hi", "ta"]) {
  const strings = flat(JSON.parse(src(`locales/${lang}.json`)));
  for (const [k, v] of strings) {
    if (COMPARATIVE.test(v)) problems.push(`locales/${lang}.json ${k}: comparative claim about myScheme`);
    if (ATTRIBUTION.test(v)) problems.push(`locales/${lang}.json ${k}: attribution text`);
    // Hindi/Tamil: match the surname-like second name; "निशा" alone is a substring of "निशान" (tick mark).
    if (/Nisha|Sai Vishal|साई विशाल|சாய் விஷால்/.test(v) && !["credits", "disclaimers.footer"].includes(k))
      problems.push(`locales/${lang}.json ${k}: names the authors outside the credit and footer strings`);
  }
}

if (problems.length) {
  console.error(problems.join("\n"));
  console.error(`\n${problems.length} audit problem(s).`);
  process.exit(1);
}
console.log(`Disclaimer audit passed: ${Object.keys(REQUIRED).length} pages/panels, credits only in footer and About, ` +
  `no comparative or attribution text in ${files.length} source files and 3 locales.`);
