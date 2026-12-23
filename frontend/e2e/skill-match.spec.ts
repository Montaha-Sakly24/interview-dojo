import path from "node:path";

import { expect, test } from "./fixtures";

const OFFER = `Backend Engineer
We are looking for a backend engineer with Python, FastAPI, PostgreSQL, Docker and Kubernetes.`;

test("CV and job offer: analysis and skill match", async ({ page, account }) => {
  await page.goto("/documents");
  await page.locator('input[type="file"]').setInputFiles(path.join(__dirname, "files", "cv.txt"));
  await expect(page.getByText("cv.txt")).toBeVisible();
  await expect(page.getByText("FastAPI").first()).toBeVisible(); // skills extracted

  await page.goto("/job-offers");
  // No offer yet: the form is already open.
  await page.getByLabel("Job title").fill("Backend Engineer");
  await page.getByPlaceholder("Paste the full job description…").fill(OFFER);
  await page.getByRole("button", { name: "Save & analyze" }).click();
  await expect(page.getByText("Kubernetes").first()).toBeVisible();

  await page.goto("/matches");
  await page.getByRole("button", { name: "Analyze the match" }).click();
  await expect(page.getByText(/Your profile covers \d+% of what this offer asks for/)).toBeVisible();
  // Kubernetes is the gap; the rest is in the CV and used in an experience.
  await expect(page.getByText("4/5 required skills")).toBeVisible();
  expect(account.name).toBe("Test Candidate");
});
