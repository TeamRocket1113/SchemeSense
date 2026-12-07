import { expect, test, type Page } from "@playwright/test";

test("household flow: 2 members -> combined matrix -> household checklist", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("cta-household").click();
  await expect(page).toHaveURL(/\/household$/);

  await page.getByTestId("shared-state").locator("select").selectOption("Tamil Nadu");
  await page.getByTestId("shared-annual_family_income").locator("input").fill("180000");

  const me = page.getByTestId("member-card").first();
  await me.getByTestId("member-age").locator("input").fill("20");
  await me.getByTestId("member-student_status").getByText("Yes", { exact: true }).click();

  await page.getByTestId("add-member").click();
  const parent = page.getByTestId("member-card").nth(1);
  await parent.getByTestId("member-label").fill("Father");
  await parent.getByTestId("member-age").locator("input").fill("52");
  await parent.getByTestId("member-occupation").getByText("Farmer", { exact: true }).click();

  await page.getByTestId("household-results").click();
  await expect(page).toHaveURL(/\/household\/results$/);
  const matrix = page.getByTestId("household-matrix");
  await expect(matrix).toBeVisible();
  await expect(matrix.locator("thead th")).toHaveCount(3);
  await expect(page.getByTestId("household-follow-up")).toBeVisible();

  const boxes = matrix.getByTestId("matrix-select");
  await boxes.nth(0).check();
  await boxes.nth(1).check();
  await page.getByTestId("go-household-checklist").click();

  await expect(page).toHaveURL(/\/household\/checklist$/);
  await expect(page.getByTestId("checklist")).toBeVisible();
  await expect(page.getByTestId("member-scheme-chip").first()).toBeVisible();
});

async function trackScheme(page: Page, slug: string) {
  await page.goto(`/schemes/${slug}`);
  await page.getByTestId("detail-track").click();
  await expect(page.getByTestId("detail-track")).toHaveAttribute("aria-pressed", "true");
}

test("scholarship conflict panel", async ({ page, request }) => {
  // Find, through the API, a scholarship pair where one carries a "no other scholarship" clause.
  const list = await request.get("/api/schemes?q=scholarship&page_size=100");
  expect(list.ok()).toBeTruthy();
  const ids: string[] = (await list.json()).items.map((s: { scheme_id: string }) => s.scheme_id);
  let pair: string[] | null = null;
  // A warning appears when either scholarship has a clause, so pair each candidate with a fixed partner.
  for (let i = 1; i < ids.length && !pair; i += 1) {
    const candidate = [ids[i], ids[0]];
    const r = await request.post("/api/scholarships/combination", { data: { scheme_ids: candidate } });
    const body = await r.json();
    if (body.scholarship_ids?.length === 2 && body.warnings?.length) pair = candidate;
  }
  expect(pair, "no scholarship pair with a conflict clause found in the first 100 results").not.toBeNull();

  await trackScheme(page, pair![0]);
  await trackScheme(page, pair![1]);
  await page.getByTestId("nav-checklist").click();
  const panel = page.getByTestId("scholarship-panel");
  await expect(panel).toBeVisible();
  const warning = panel.getByTestId("conflict-warning").first();
  await expect(warning).toBeVisible();
  await expect(warning.getByTestId("conflict-clause")).not.toBeEmpty();
  await expect(panel).toContainText("Estimate");
  await expect(panel).toContainText("Amounts are estimates");
});
