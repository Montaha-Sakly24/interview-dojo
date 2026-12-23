import { expect, startInterview, test } from "./fixtures";

// The browser's microphone plays e2e/files/answer.wav once (see playwright.config.ts):
// the room must hear it, stop by itself after the silence, and show the transcript.
test("video room: hands-free answer, review, then the next question", async ({ page, account }) => {
  // No voice (as on a bare Linux): the question ends at once, and the room must still
  // wait for the live connection before it listens.
  await page.addInitScript(() => Reflect.deleteProperty(window, "speechSynthesis"));
  await startInterview(page, { topics: "1", format: "Video" });
  await expect(page).toHaveURL(/\/room$/);
  await expect(page.getByRole("img", { name: "AI recruiter: Ready" })).toBeVisible();

  await page.getByRole("button", { name: "Turn on camera and start" }).click();
  await expect(page.getByLabel("Your camera")).toBeVisible();
  await expect(page.getByText(/How have you used .+ in a project\?/)).toBeVisible();
  await expect(page.getByText(/^Listening \d/)).toBeVisible();

  // The words appear while the candidate is still speaking.
  await expect(page.getByLabel("Live captions")).toContainText("I would add");
  await expect(page.getByText(/^Listening \d/)).toBeVisible();

  // No click: recording ends after the silence that follows the answer.
  const transcript = page.getByText("I would add an index on the filtered column and check the plan with EXPLAIN.");
  await expect(transcript).toBeVisible({ timeout: 40_000 });
  await expect(page.getByText(/Sending in \d s/)).toBeVisible();

  // Edit stops the countdown.
  await page.getByRole("button", { name: "Edit" }).click();
  await page.waitForTimeout(5_000); // longer than the countdown
  await expect(page.getByRole("textbox")).toHaveValue(/I would add an index/);

  await page.getByRole("button", { name: "Send now" }).click();
  await expect(page.getByText("Last answer")).toBeVisible();
  await expect(page.getByText("180 words/min").first()).toBeVisible(); // 15 words in 5 s (offline)
  expect(account.email).toBeTruthy();
});

test("video room: the connection drops mid-answer and nothing is lost", async ({ page, account }) => {
  let drop = () => {};
  await page.routeWebSocket(/\/live$/, (socket) => {
    const server = socket.connectToServer();
    drop = () => {
      server.close();
      socket.close();
    };
  });
  const uploads: string[] = [];
  page.on("request", (r) => r.url().includes("/transcribe") && uploads.push(r.url()));

  await startInterview(page, { topics: "1", format: "Video" });
  await page.getByRole("button", { name: "Turn on camera and start" }).click();
  await expect(page.getByLabel("Live captions")).toContainText("I would add", { timeout: 30_000 });
  drop();

  // The recording made in the browser is uploaded instead.
  await expect(page.getByText(/Sending in \d s/)).toBeVisible({ timeout: 40_000 });
  expect(uploads).toHaveLength(1);
  await expect(page.getByText("Last answer")).toBeVisible();
  expect(account.email).toBeTruthy();
});
