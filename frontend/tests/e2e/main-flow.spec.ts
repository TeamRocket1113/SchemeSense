import { expect, test } from "@playwright/test";

// Main flow: life event -> profile -> results -> breakdown -> what-if -> checklist + graph -> chat.
test("main flow", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("event-starting_college").click();

  // Pre-filled fields are visible and editable before anything is evaluated.
  const prefill = page.getByTestId("prefill");
  await expect(prefill).toBeVisible();
  await expect(page.getByTestId("prefill-student_status")).toBeVisible();
  await expect(page.getByTestId("prefill-current_course_level").locator("select")).toHaveValue("undergraduate");
  await page.getByTestId("confirm-event").click();

  // Profile: state, age, income.
  await expect(page).toHaveURL(/\/profile$/);
  await page.getByTestId("field-state").locator("select").selectOption("Tamil Nadu");
  await page.getByTestId("field-age").locator("input").fill("21");
  await page.getByTestId("field-annual_family_income").locator("input").fill("320000");
  await expect(page.getByTestId("follow-up-resolves")).toContainText(/\d+/);
  await page.getByTestId("see-results").click();

  // Results: three groups with counts, status badges with text.
  await expect(page).toHaveURL(/\/results$/);
  await expect(page.getByTestId("group-likely_eligible")).toBeVisible();
  await expect(page.getByTestId("group-not_eligible")).toBeVisible();
  const card = page.getByTestId("scheme-card").first();
  await expect(card).toBeVisible();
  await card.getByTestId("track").click();
  await page.getByTestId("scheme-card").nth(1).getByTestId("track").click();

  // Breakdown of a not-eligible scheme.
  await page.getByTestId("group-not_eligible").click();
  const failing = page.locator('[data-testid="scheme-card"][data-status="NOT_ELIGIBLE"]').first();
  await expect(failing.getByTestId("why")).toContainText("Fails:");
  await failing.getByTestId("view-breakdown").click();
  await expect(page.getByTestId("breakdown")).toBeVisible();
  await expect(page.getByTestId("display-label")).toHaveText("Not eligible");
  const failRow = page.locator('[data-testid="condition-row"][data-result="FAIL"]').first();
  await expect(failRow).toBeVisible();
  await failRow.getByTestId("expand-condition").click();
  await expect(page.getByTestId("condition-details").first()).toContainText("“");

  // What-if drawer with disclaimer and a before -> after change.
  await page.getByTestId("detail-whatif").click();
  const drawer = page.getByTestId("whatif-drawer");
  await expect(drawer.getByTestId("whatif-disclaimer")).toContainText("informational only");
  await drawer.getByTestId("whatif-attribute").selectOption("annual_family_income");
  await drawer.getByLabel(/annual family income/i).fill("100000");
  await drawer.getByTestId("whatif-run").click();
  await expect(drawer.getByTestId("whatif-result")).toBeVisible();
  await page.keyboard.press("Escape");

  // Checklist with merged items, unlocks ranking and graph.
  await page.getByTestId("nav-checklist").click();
  await expect(page.getByTestId("checklist")).toBeVisible();
  const item = page.getByTestId("checklist-item").first();
  await expect(item.getByTestId("needed-by").first()).toBeVisible();
  await item.getByRole("checkbox").check();
  await expect(item.getByRole("checkbox")).toBeChecked();
  await expect(page.getByTestId("unlock-item").first()).toBeVisible();
  await expect(page.getByTestId("graph-canvas")).toBeVisible();
  await expect(page.locator(".react-flow__node").first()).toBeVisible();

  // Chat: a cited answer; citation chip opens the cited section; an action chip works.
  await page.getByTestId("chat-open").click();
  const chat = page.getByTestId("chat-sheet");
  await chat.getByTestId("chat-input").fill("What documents are needed for this scheme?");
  await chat.getByTestId("chat-send").click();
  const answer = chat.locator('[data-testid="chat-answer"], [data-testid="chat-not-in-source"]').last();
  await expect(answer).toBeVisible();
  // The streaming indicator disappears once the final event arrives.
  await expect(chat.getByRole("status", { name: "Finding the answer" })).toHaveCount(0, { timeout: 30_000 });
  await expect(answer).not.toBeEmpty();
});

test("chat citation and action click", async ({ page, request }) => {
  const list = await request.get("/api/schemes?q=scholarship&page_size=1");
  const slug: string = (await list.json()).items[0].slug;
  await page.goto(`/schemes/${slug}?tab=overview`);
  await page.getByTestId("chat-open").click();
  const chat = page.getByTestId("chat-sheet");
  await chat.getByTestId("chat-input").fill("What are the benefits of this scheme?");
  await chat.getByTestId("chat-send").click();
  const answer = chat.getByTestId("chat-answer").last();
  await expect(answer).toBeVisible({ timeout: 30_000 });
  await expect(chat.getByRole("status", { name: "Finding the answer" })).toHaveCount(0, { timeout: 30_000 });

  // Action chip: "Add to checklist" adds the scheme (checklist count in the header becomes 1).
  await chat.locator('[data-testid="chat-action"][data-action="add_to_checklist"]').click();
  await expect(page.getByTestId("nav-checklist")).toContainText("1");

  // Citation chip: opens the cited section of the scheme's source text.
  const chip = chat.getByTestId("citation-chip").first();
  await expect(chip).toBeVisible();
  await chip.click();
  await expect(page).toHaveURL(new RegExp(`/schemes/${slug}#.+`));
  const sectionId = decodeURIComponent(new URL(page.url()).hash.slice(1));
  await expect(page.locator(`[id="${sectionId}"][data-testid="source-section"]`)).toBeVisible();
});
