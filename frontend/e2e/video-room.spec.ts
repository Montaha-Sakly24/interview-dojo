import { expect, startInterview, test } from "./fixtures";

// The browser's microphone plays e2e/files/answer.wav once (see playwright.config.ts):
// the room must hear it, stop by itself after the silence, and show the transcript.
test("video room: hands-free answer, review, then the next question", async ({ page, account }) => {
  await startInterview(page, { topics: "1", format: "Video" });
  await expect(page).toHaveURL(/\/room$/);
  await expect(page.getByRole("img", { name: "AI recruiter: Ready" })).toBeVisible();

  await page.getByRole("button", { name: "Turn on camera and start" }).click();
  await expect(page.getByLabel("Your camera")).toBeVisible();
  await expect(page.getByText(/How have you used .+ in a project\?/)).toBeVisible();
  await expect(page.getByText(/^Listening \d/)).toBeVisible();

  // No click: recording ends after the silence that follows the answer.
  const transcript = page.getByText("I would add an index on the filtered column and check the plan with EXPLAIN.");
  await expect(transcript).toBeVisible({ timeout: 40_000 });
  await expect(page.getByText(/Sending in \d s/)).toBeVisible();

  // Edit stops the countdown.
  await page.getByRole("button", { name: "Edit" }).click();
  await page.waitForTimeout(9_000);
  await expect(page.getByRole("textbox")).toHaveValue(/I would add an index/);

  await page.getByRole("button", { name: "Send now" }).click();
  await expect(page.getByText("Last answer")).toBeVisible();
  await expect(page.getByText("180 words/min").first()).toBeVisible(); // 15 words in 5 s (offline)
  expect(account.email).toBeTruthy();
});
