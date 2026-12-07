import { expect, test } from "@playwright/test";

// Phase 11: the language switcher changes UI strings and API-rendered text (labels, condition
// explanations, disclaimers) while the decisions and figures stay identical; scheme text keeps the
// official English, and without a configured translator the page says so instead of translating.
const PROFILE = { state: "Tamil Nadu", age: 21, annual_family_income: 320000 };

test("Hindi and Tamil across profile, results, scheme, household and checklist", async ({ page, request }) => {
  // Decisions are language-independent (same request through the API).
  const en = await (await request.post("/api/eligibility/evaluate?lang=en", { data: { profile: PROFILE } })).json();
  const hi = await (await request.post("/api/eligibility/evaluate?lang=hi", { data: { profile: PROFILE } })).json();
  expect(hi.totals).toEqual(en.totals);

  await page.goto("/");
  await page.getByTestId("language-select").selectOption("hi");
  await expect(page.locator("html")).toHaveAttribute("lang", "hi");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("जानिए");
  // Persisted for the session only.
  expect(await page.evaluate(() => sessionStorage.getItem("ss.lang"))).toBe("hi");
  expect(await page.evaluate(() => localStorage.getItem("ss.lang"))).toBeNull();

  // Life events come from the API in Hindi.
  await expect(page.getByTestId("event-farming")).toContainText("खेती");

  // Profile form labels and state names in Hindi; the value sent stays the official name.
  await page.goto("/profile");
  const state = page.getByTestId("field-state").locator("select");
  await expect(state.locator('option[value="Tamil Nadu"]')).toHaveText("तमिलनाडु");
  await state.selectOption("Tamil Nadu");
  await page.getByTestId("field-age").locator("input").fill("21");
  await page.getByTestId("field-annual_family_income").locator("input").fill("320000");
  await page.getByTestId("see-results").click();

  // Results: Hindi group names; a failing card keeps the rupee figures exactly.
  await expect(page.getByTestId("group-not_eligible")).toContainText("पात्र नहीं");
  await page.getByTestId("group-not_eligible").click();
  const failing = page.locator('[data-testid="scheme-card"][data-status="NOT_ELIGIBLE"]').first();
  await expect(failing.getByTestId("why")).toContainText("विफल:");
  await failing.getByTestId("view-breakdown").click();
  await expect(page.getByTestId("display-label")).toHaveText("पात्र नहीं");
  await expect(page.getByTestId("breakdown")).toContainText("आवश्यकता");

  // Scheme text: official English always, machine translation beside it on request.
  await page.goto("/schemes/aadtsrs?tab=sources");
  await expect(page.getByTestId("source-section").first()).toContainText("आधिकारिक पाठ (अंग्रेज़ी)");
  await expect(page.getByTestId("source-section").first().locator('[lang="en"]').first()).not.toBeEmpty();
  await page.getByTestId("translate-section").first().click();
  // No translator is configured in this environment: the page says so and keeps the English.
  const status = await (await request.get("/api/translate/status")).json();
  if (!status.available) {
    await expect(page.getByTestId("translation-fallback").first()).toContainText("अंग्रेज़ी");
  } else {
    await expect(page.locator('[data-testid="section-translation"], [data-testid="translation-fallback"]').first()).toBeVisible();
  }

  // Tamil: household screen and checklist.
  await page.getByTestId("language-select").selectOption("ta");
  await page.goto("/household");
  await expect(page.getByTestId("household-shared")).toContainText("குடும்ப");
  await page.goto("/checklist");
  await expect(page.locator("main")).toContainText("சரிபார்ப்புப் பட்டியல்");
  await expect(page.locator("footer")).toContainText("நிஷா மற்றும் சாய் விஷால்");
});
