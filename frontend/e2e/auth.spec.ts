import { API, PASSWORD, createAccount, deleteAccount, expect, test } from "./fixtures";

test("register, sign out and sign back in", async ({ page, request }) => {
  const email = `e2e-register-${Date.now()}-${process.pid}@example.com`;

  await page.goto("/register");
  await page.getByLabel("Full name").fill("Robin Tester");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/^Password/).fill(PASSWORD);
  await page.getByRole("button", { name: /create/i }).click();

  // A new account starts with its CV.
  await expect(page).toHaveURL(/\/documents/);
  await expect(page.getByText("Robin Tester")).toBeVisible();

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/login/);

  // Next.js keeps the register page in the DOM (hidden) for a fast "back": use what is visible.
  await page.getByLabel("Email").filter({ visible: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).filter({ visible: true }).fill(PASSWORD);
  await page.getByRole("button", { name: /sign in/i }).click();
  await expect(page).toHaveURL(/\/dashboard/);

  const login = await request.post(`${API}/auth/login`, { form: { username: email, password: PASSWORD } });
  await deleteAccount(request, { email, name: "", token: (await login.json()).access_token });
});

test("a wrong password is refused", async ({ page, request }) => {
  const account = await createAccount(request);
  await page.goto("/login");
  await page.getByLabel("Email").fill(account.email);
  await page.getByLabel("Password").fill("not-the-password");
  await page.getByRole("button", { name: /sign in/i }).click();

  await expect(page.getByText(/incorrect|invalid/i)).toBeVisible();
  await expect(page).toHaveURL(/\/login/);
  await deleteAccount(request, account);
});

test("private pages send visitors to the login page", async ({ page }) => {
  await page.goto("/progress");
  await expect(page).toHaveURL(/\/login/);
});
