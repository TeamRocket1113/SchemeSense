// Locale completeness check (CLAUDE.md rule 14: all UI strings live in translation files).
//   node scripts/check-locales.mjs
// Fails when hi/ta miss or add keys, when a translation's {{placeholders}} differ from English,
// when a translation is empty, or when the code uses a static t("key") that en.json lacks.
// It checks completeness only; it says nothing about translation quality (see
// backend/eval/translation_validation.py for the human rating sheets).
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const load = (l) => JSON.parse(fs.readFileSync(path.join(root, "src", "locales", `${l}.json`), "utf8"));
const flat = (o, p = "") =>
  Object.entries(o).flatMap(([k, v]) => (v && typeof v === "object" ? flat(v, `${p}${k}.`) : [[`${p}${k}`, v]]));
const ph = (s) => new Set([...String(s).matchAll(/\{\{\s*(\w+)\s*\}\}/g)].map((m) => m[1]));

const en = new Map(flat(load("en")));
const problems = [];
for (const lang of ["hi", "ta"]) {
  const tr = new Map(flat(load(lang)));
  for (const k of en.keys()) if (!tr.has(k)) problems.push(`${lang}: missing ${k}`);
  for (const k of tr.keys()) if (!en.has(k)) problems.push(`${lang}: extra ${k}`);
  for (const [k, v] of tr) {
    if (!en.has(k)) continue;
    if (typeof v !== "string" || !v.trim()) problems.push(`${lang}: empty ${k}`);
    const a = [...ph(en.get(k))].sort().join(","), b = [...ph(v)].sort().join(",");
    if (a !== b) problems.push(`${lang}: placeholders differ in ${k} (en: ${a || "-"}, ${lang}: ${b || "-"})`);
  }
}

const files = [];
const walk = (d) => fs.readdirSync(d, { withFileTypes: true }).forEach((e) => {
  const p = path.join(d, e.name);
  if (e.isDirectory()) walk(p); else if (/\.tsx?$/.test(e.name)) files.push(p);
});
walk(path.join(root, "src"));
for (const f of files) {
  const src = fs.readFileSync(f, "utf8");
  for (const m of src.matchAll(/\bt\(\s*["']([\w.]+)["']/g)) {
    const k = m[1];
    if (!en.has(k) && !en.has(`${k}_one`) && !en.has(`${k}_other`)) problems.push(`${path.relative(root, f)}: unknown key ${k}`);
  }
}

if (problems.length) {
  console.error(problems.join("\n"));
  console.error(`\n${problems.length} locale problem(s).`);
  process.exit(1);
}
console.log(`Locales complete: ${en.size} keys in en, hi and ta; every static key used in src exists.`);
