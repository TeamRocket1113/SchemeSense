// Lighthouse for the results and scheme-detail pages (Phase 10 acceptance: performance and
// accessibility >= 90). Both pages need a profile in sessionStorage, which is per tab, so this
// uses a Lighthouse user flow: puppeteer stores a test profile in the tab, then Lighthouse
// navigates that same tab without resetting storage.
//
// Usage: npm run build && npm run preview   (in another terminal; backend running)
//        npm run lighthouse [-- baseUrl]      (optional CHROME_PATH=<chrome executable>)
import fs from "node:fs";
import { startFlow } from "lighthouse";
import { chromium } from "@playwright/test";
import puppeteer from "puppeteer-core";

const base = process.argv[2] ?? "http://localhost:4173";
// Defaults to Playwright's bundled Chromium (npx playwright install chromium).
const chromePath = process.env.CHROME_PATH || undefined;

// Test profile (scenario 1 of CLAUDE.md section 4); stays in the test browser's session only.
const profile = {
  state: "Tamil Nadu", age: 21, gender: "female", social_category: "OBC", annual_family_income: 250000,
  student_status: true, education_level: "class_12", current_course_level: "undergraduate",
};

const res = await fetch(`${base}/api/eligibility/evaluate`, {
  method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ profile, filters: { state: profile.state } }),
});
if (!res.ok) throw new Error(`evaluate failed: ${res.status}`);
const evaluated = await res.json();
const slug = (evaluated.not_eligible[0] ?? evaluated.possibly_eligible[0]).slug;

// Playwright launches Chromium (puppeteer's own launcher fails on some Windows setups);
// puppeteer connects to it over the DevTools port for Lighthouse.
const pw = await chromium.launch({ executablePath: chromePath, headless: true, args: ["--remote-debugging-port=9333"] });
const browser = await puppeteer.connect({ browserURL: "http://127.0.0.1:9333", defaultViewport: null });
const page = await browser.newPage();
await page.goto(base);
await page.evaluate((p) => sessionStorage.setItem("ss.profile", JSON.stringify(p)), profile);

const flow = await startFlow(page, { name: "SchemeSense results and detail", flags: { disableStorageReset: true } });
const pages = { results: `${base}/results`, detail: `${base}/schemes/${slug}?tab=eligibility` };
for (const [name, url] of Object.entries(pages)) {
  await flow.navigate(url, {
    name,
    flags: { disableStorageReset: true, onlyCategories: ["performance", "accessibility", "best-practices"] },
  });
}
const result = await flow.createFlowResult();
fs.mkdirSync("lighthouse-report", { recursive: true });
fs.writeFileSync("lighthouse-report/flow.html", await flow.generateReport());
fs.writeFileSync("lighthouse-report/flow.json", JSON.stringify(result));

let ok = true;
for (const step of result.steps) {
  const c = step.lhr.categories;
  const scores = Object.fromEntries(Object.entries(c).map(([k, v]) => [k, Math.round(v.score * 100)]));
  console.log(`${step.name.padEnd(8)} ${JSON.stringify(scores)}  ${step.lhr.finalDisplayedUrl}`);
  if (scores.performance < 90 || scores.accessibility < 90) ok = false;
  for (const a of Object.values(step.lhr.audits)) {
    if (a.score !== null && a.score < 0.9 && (a.scoreDisplayMode === "binary" || a.scoreDisplayMode === "numeric")) {
      console.log(`    - ${a.id}: ${a.displayValue ?? a.score}`);
    }
  }
}
await browser.disconnect();
await pw.close();
console.log(ok ? "PASS: performance and accessibility >= 90" : "FAIL: a score is below 90");
process.exitCode = ok ? 0 : 1;
