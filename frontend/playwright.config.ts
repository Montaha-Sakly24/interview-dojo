import path from "node:path";

import { defineConfig, devices } from "@playwright/test";

// End-to-end tests: the real web app and the real API, with the AI in offline mode
// (deterministic stand-ins, no Ollama: see backend/src/dojo/ai/offline.py).
// Ports 3001 and 8001, so a dev server already running on 3000/8000 is not touched.

const CI = !!process.env.CI;
const WEB = "http://localhost:3001";
const API = "http://localhost:8001/api/v1";
const ANSWER = path.join(__dirname, "e2e", "files", "answer.wav");

export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: true,
  workers: CI ? 2 : undefined,
  retries: CI ? 1 : 0,
  forbidOnly: CI,
  reporter: CI ? [["github"], ["html", { open: "never" }]] : [["list"]],
  use: {
    baseURL: WEB,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    permissions: ["microphone", "camera"],
  },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        launchOptions: {
          args: [
            // A fake camera, and a recorded answer as the microphone (played once).
            "--use-fake-ui-for-media-stream",
            "--use-fake-device-for-media-stream",
            `--use-file-for-fake-audio-capture=${ANSWER}%noloop`,
            "--autoplay-policy=no-user-gesture-required",
          ],
        },
      },
    },
  ],
  webServer: [
    {
      command: "uv run uvicorn dojo.main:app --port 8001",
      cwd: path.join(__dirname, "..", "backend"),
      url: `${API}/health`,
      reuseExistingServer: !CI,
      timeout: 120_000,
      env: { AI_BACKEND: "offline", CORS_ORIGINS: `["${WEB}"]` },
    },
    {
      // A production build, locally too: the dev server compiles pages on first visit,
      // which makes timings flaky, and the build is what users get.
      command: "npm run build && npm run start -- --port 3001",
      url: WEB,
      reuseExistingServer: !CI,
      timeout: 240_000,
      env: { NEXT_PUBLIC_API_URL: API },
    },
  ],
});
