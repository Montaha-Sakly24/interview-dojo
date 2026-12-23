import { type APIRequestContext, test as base, expect } from "@playwright/test";

export const API = "http://localhost:8001/api/v1";
export const PASSWORD = "e2e-password-1";

export type Account = { email: string; name: string; token: string };

let counter = 0;

/** A fresh user per test (tests run in parallel), deleted afterwards. */
export async function createAccount(request: APIRequestContext, name = "Test Candidate"): Promise<Account> {
  const email = `e2e-${Date.now()}-${process.pid}-${counter++}@example.com`;
  const created = await request.post(`${API}/auth/register`, { data: { email, password: PASSWORD, full_name: name } });
  expect(created.ok()).toBeTruthy();
  const login = await request.post(`${API}/auth/login`, { form: { username: email, password: PASSWORD } });
  const { access_token: token } = await login.json();
  return { email, name, token };
}

export async function deleteAccount(request: APIRequestContext, account: Account) {
  await request.delete(`${API}/users/me`, { headers: { Authorization: `Bearer ${account.token}` } });
}

/** `account`: a user who is already signed in when the test opens a page. */
export const test = base.extend<{ account: Account }>({
  account: async ({ page, request }, provide) => {
    const account = await createAccount(request);
    const login = await request.post(`${API}/auth/login`, { form: { username: account.email, password: PASSWORD } });
    const pair = await login.json();
    await page.addInitScript(([access, refresh]) => {
      localStorage.setItem("dojo.access", access);
      localStorage.setItem("dojo.refresh", refresh);
    }, [pair.access_token, pair.refresh_token] as const);
    await provide(account);
    await deleteAccount(request, account);
  },
});

export { expect };

/** Start an interview from a role template (typed practice by default). */
export async function startInterview(
  page: import("@playwright/test").Page,
  {
    topics = "1",
    format = "Typed",
    mode = "Practice",
  }: { topics?: string; format?: "Typed" | "Voice" | "Video"; mode?: "Practice" | "Realistic" } = {},
) {
  await page.goto("/interviews/new");
  await page.getByRole("combobox").filter({ hasText: "No specific role" }).selectOption("template:backend-developer");
  await page.getByRole("combobox").filter({ hasText: /topics?$/ }).selectOption(topics);
  await page.getByRole("button", { name: mode, exact: true }).click();
  await page.getByRole("button", { name: format, exact: true }).click();
  await page.getByRole("button", { name: /^(Start the|Enter the)/ }).click();
}
