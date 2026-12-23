import { expect, startInterview, test } from "./fixtures";

// Offline AI: an answer under 12 words is weak and gets a follow-up; a longer one moves on.
const STRONG =
  "I designed the orders table, added a composite index on customer and date, " +
  "and checked with EXPLAIN ANALYZE that the query used it, going from two seconds to ninety milliseconds.";

test("a practice interview: feedback, a follow-up, then the report", async ({ page, account }) => {
  await startInterview(page, { topics: "1" });
  await expect(page).toHaveURL(/\/interviews\/[0-9a-f-]+$/);
  await expect(page.getByText(/How have you used .+ in a project\?/)).toBeVisible();

  const answer = page.getByPlaceholder(/Type your answer/);
  await answer.fill("I used it a bit.");
  await page.getByRole("button", { name: "Send answer" }).click();

  // The Evaluator scores it, the Coach answers, and a follow-up is asked.
  await expect(page.getByText("A good start, but too short to show what you know.")).toBeVisible();
  await expect(page.getByText(/Can you give a concrete example about/)).toBeVisible();

  await answer.fill(STRONG);
  await page.getByRole("button", { name: "Send answer" }).click();
  await expect(page.getByText("Well explained, with a concrete example.")).toBeVisible();

  await page.getByRole("button", { name: "Generate my report" }).click();
  await expect(page).toHaveURL(/\/report$/);
  await expect(page.getByText("Interview report")).toBeVisible();
  await expect(page.getByText(/You answered 2 questions with an overall score of/)).toBeVisible();
  await expect(page.getByText("How you spoke")).toHaveCount(0); // typed: no delivery section

  // The skills practiced show up on the progress page.
  await page.getByRole("link", { name: "Progress" }).click();
  await expect(page.getByText(/answers? · /).first()).toBeVisible();
  expect(account.email).toContain("@example.com");
});

test("a realistic interview: nothing until the end, then all the feedback", async ({ page, account }) => {
  await startInterview(page, { topics: "1", mode: "Realistic" });
  await page.getByPlaceholder(/Type your answer/).fill("I used it a bit.");
  await page.getByRole("button", { name: "Send answer" }).click();
  await expect(page.getByText(/Can you give a concrete example about/)).toBeVisible();
  await expect(page.getByText("Overall")).toHaveCount(0);

  await page.getByPlaceholder(/Type your answer/).fill(STRONG);
  await page.getByRole("button", { name: "Send answer" }).click();
  await expect(page.getByRole("button", { name: "Generate my report" })).toBeVisible();

  // The feedback is written after the response: the page picks it up without a reload.
  await expect(page.getByText("A good start, but too short to show what you know.")).toBeVisible();
  await expect(page.getByText("Well explained, with a concrete example.")).toBeVisible();
  await expect(page.getByText(/The Coach is writing/)).toHaveCount(0);
  expect(account.email).toBeTruthy();
});
